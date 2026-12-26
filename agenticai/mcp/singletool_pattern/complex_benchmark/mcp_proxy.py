import argparse
import asyncio
import json
import os
import re
import shlex
import time
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastmcp import Client, FastMCP
from opentelemetry import trace
from pydantic import BaseModel, Field

CATALOG_INLINE_THRESHOLD = 15
REF_EXACT_RE = re.compile(r"^\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}$")
REF_INLINE_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")
WHEN_RE = re.compile(r"^\s*(.+?)\s*(==|!=)\s*(.+?)\s*$")

tracer = trace.get_tracer("mcp_proxy")


class PlanStep(BaseModel):
    tool: str
    args: Dict[str, Any] = Field(default_factory=dict)
    save_as: Optional[str] = None


class SpanLogger:
    """Writes OTel-compatible span events to JSONL alongside opentelemetry-api spans."""

    def __init__(self, trace_file: Optional[Path]):
        self.trace_file = trace_file

    def record(self, name: str, start_ns: int, end_ns: int, attrs: Dict[str, Any]) -> None:
        if not self.trace_file:
            return
        entry = {
            "span": name,
            "start_ms": round(start_ns / 1e6, 3),
            "duration_ms": round((end_ns - start_ns) / 1e6, 3),
            "attributes": attrs,
        }
        with self.trace_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _format_type(schema: Dict[str, Any]) -> str:
    if "anyOf" in schema:
        parts = [_format_type(s) for s in schema["anyOf"] if s.get("type") != "null"]
        return "|".join(parts) or "any"
    t = schema.get("type", "any")
    if t == "array":
        return f"list[{_format_type(schema.get('items', {}))}]"
    if t == "object":
        add = schema.get("additionalProperties")
        if isinstance(add, dict):
            return f"dict[str,{_format_type(add)}]"
        return "dict"
    return t


def _compact_signature(tool: Any) -> str:
    schema = getattr(tool, "inputSchema", None) or {}
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    params = []
    for name, pschema in props.items():
        ptype = _format_type(pschema)
        if name in required:
            params.append(f"{name}:{ptype}")
        else:
            params.append(f"{name}:{ptype}={json.dumps(pschema.get('default', None))}")
    first_line = (
        (getattr(tool, "description", "") or "").strip().splitlines()[0]
        if getattr(tool, "description", None)
        else ""
    )
    sig = f"- {tool.name}({', '.join(params)})"
    return f"{sig} — {first_line}" if first_line else sig


def _lookup_path(store: Dict[str, Any], dotted: str) -> Any:
    cur: Any = store
    for p in dotted.split("."):
        if isinstance(cur, dict) and p in cur:
            cur = cur[p]
        elif isinstance(cur, list) and p.isdigit() and int(p) < len(cur):
            cur = cur[int(p)]
        else:
            raise KeyError(f"Reference '{dotted}' not found at '{p}'")
    return cur


def _resolve_refs(obj: Any, store: Dict[str, Any]) -> Any:
    if isinstance(obj, str):
        m = REF_EXACT_RE.match(obj)
        if m:
            return _lookup_path(store, m.group(1))
        if "{{" in obj:
            return REF_INLINE_RE.sub(lambda m: str(_lookup_path(store, m.group(1))), obj)
        return obj
    if isinstance(obj, list):
        return [_resolve_refs(v, store) for v in obj]
    if isinstance(obj, dict):
        return {k: _resolve_refs(v, store) for k, v in obj.items()}
    return obj


def _eval_when(expr: str, store: Dict[str, Any]) -> bool:
    m = WHEN_RE.match(expr)
    if not m:
        return bool(_resolve_refs(expr, store))
    lhs_raw, op, rhs_raw = m.groups()
    lhs = _resolve_refs(lhs_raw.strip(), store)
    try:
        rhs = json.loads(rhs_raw.strip())
    except Exception:
        rhs = rhs_raw.strip().strip("\"'")
    return (lhs == rhs) if op == "==" else (lhs != rhs)


def _extract_result(res: Any) -> tuple[bool, Any]:
    is_err = bool(getattr(res, "is_error", False))
    texts = [getattr(b, "text", "") for b in (getattr(res, "content", None) or []) if getattr(b, "text", None)]
    raw_text = "\n".join(texts).strip()
    parsed: Any = raw_text
    if raw_text:
        try:
            parsed = json.loads(raw_text)
        except Exception:
            parsed = raw_text
    if isinstance(parsed, dict) and "error" in parsed:
        is_err = True
    return is_err, parsed


def _prune_empty(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _prune_empty(v) for k, v in obj.items() if v is not None and v != "" and v != [] and v != {}}
    if isinstance(obj, list):
        return [_prune_empty(v) for v in obj if v is not None]
    return obj


def _compact_json(obj: Any) -> str:
    return json.dumps(_prune_empty(obj), separators=(",", ":"), ensure_ascii=False)


def _merge_defaults(step_args: Dict[str, Any], defaults: Optional[Dict[str, Any]], tool_schema: Dict[str, Any]) -> Dict[str, Any]:
    if not defaults:
        return dict(step_args)
    props = set(tool_schema.get("properties", {}).keys())
    merged = {k: v for k, v in defaults.items() if not props or k in props}
    merged.update(step_args)
    return merged


def _preflight_validate(
    steps: List[PlanStep],
    catalog: Dict[str, Any],
    defaults: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    errors = []
    known_aliases: set[str] = set()
    for idx, step in enumerate(steps):
        if step.tool not in catalog:
            errors.append(
                {
                    "step": idx,
                    "tool": step.tool,
                    "error": f"Unknown tool '{step.tool}'. Available: {sorted(catalog.keys())}",
                }
            )
            continue
        schema = getattr(catalog[step.tool], "inputSchema", None) or {}
        required = set(schema.get("required", []))
        props = set(schema.get("properties", {}).keys())
        arg_map = _merge_defaults(step.args, defaults, schema)

        missing = sorted(required - set(arg_map.keys()))
        if missing:
            errors.append({"step": idx, "tool": step.tool, "error": f"Missing args: {missing}"})
        unknown = sorted(set(arg_map.keys()) - props) if props else []
        if unknown:
            errors.append({"step": idx, "tool": step.tool, "error": f"Unknown args: {unknown}"})
        for ref in REF_INLINE_RE.findall(json.dumps(arg_map)):
            root = ref.split(".")[0]
            if root not in known_aliases:
                errors.append({"step": idx, "tool": step.tool, "error": f"Unknown ref '{{{{{ref}}}}}'"})
        if step.save_as:
            known_aliases.add(step.save_as)
    return errors


def _project(data: Any, pick: Optional[List[str]]) -> Any:
    if not pick or not isinstance(data, dict):
        return data
    return {k: data[k] for k in pick if k in data}


class PersistentUpstream:
    """Maintains one warm FastMCP Client connection bound to the active event loop."""

    def __init__(self, transport: Any, auth: Optional[str] = None):
        self.transport = transport
        self.auth = auth
        self._client: Optional[Client] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._lock: Optional[asyncio.Lock] = None

    def _new_client(self) -> Client:
        return Client(self.transport, auth=self.auth) if self.auth else Client(self.transport)

    async def get_client(self) -> Client:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._loop is not loop:
            self._lock = asyncio.Lock()
            self._client = None
            self._loop = loop
        async with self._lock:
            if self._client is None:
                c = self._new_client()
                await c.__aenter__()
                self._client = c
            return self._client

    async def call_tool(self, name: str, args: Dict[str, Any]) -> Any:
        try:
            client = await self.get_client()
            return await client.call_tool(name, args, raise_on_error=False)
        except Exception:
            if self._lock is not None:
                async with self._lock:
                    if self._client is not None:
                        try:
                            await self._client.__aexit__(None, None, None)
                        except Exception:
                            pass
                        self._client = None
            client = await self.get_client()
            return await client.call_tool(name, args, raise_on_error=False)


async def build_proxy_server(
    transport: Any,
    trace_file: Optional[Path],
    auth: Optional[str] = None,
) -> FastMCP:
    span_log = SpanLogger(trace_file)
    upstream = PersistentUpstream(transport, auth=auth)

    t0 = time.perf_counter_ns()
    async with upstream._new_client() as disc_client:
        upstream_tools = await disc_client.list_tools()
    span_log.record(
        "proxy.discover_upstream",
        t0,
        time.perf_counter_ns(),
        {"upstream": str(transport), "tool_count": len(upstream_tools)},
    )

    catalog: Dict[str, Any] = {t.name: t for t in upstream_tools}
    signatures = [_compact_signature(t) for t in upstream_tools]
    inline_catalog = len(upstream_tools) <= CATALOG_INLINE_THRESHOLD

    mcp = FastMCP("Adaptive-Declarative-MCP-Proxy")

    if not inline_catalog:
        @mcp.tool()
        def discover_tools(query: str, limit: int = 10) -> str:
            """Search upstream tools by keyword and return compact signatures."""
            terms = [w.lower() for w in re.split(r"\W+", query) if w]
            scored = []
            for t, sig in zip(upstream_tools, signatures):
                hay = f"{t.name} {getattr(t, 'description', '')}".lower()
                scored.append((sum(hay.count(term) for term in terms), sig))
            scored.sort(key=lambda x: x[0], reverse=True)
            return "\n".join(sig for _, sig in scored[:limit])

    catalog_block = (
        "Upstream tools:\n" + "\n".join(signatures)
        if inline_catalog
        else f"Upstream has {len(upstream_tools)} tools; call discover_tools(query) first."
    )

    async def execute_plan(
        steps: List[PlanStep],
        defaults: Optional[Dict[str, Any]] = None,
        return_mode: Literal["last", "selected", "all"] = "last",
        pick: Optional[List[str]] = None,
    ) -> str:
        plan_t0 = time.perf_counter_ns()
        with tracer.start_as_current_span("proxy.execute_plan") as root_span:
            root_span.set_attribute("plan.step_count", len(steps))

            pf_t0 = time.perf_counter_ns()
            validation_errors = _preflight_validate(steps, catalog, defaults)
            pf_t1 = time.perf_counter_ns()
            span_log.record(
                "proxy.preflight_validate",
                pf_t0,
                pf_t1,
                {"step_count": len(steps), "error_count": len(validation_errors)},
            )
            if validation_errors:
                return _compact_json(
                    {"status": "validation_failed", "executed_steps": 0, "errors": validation_errors}
                )

            store: Dict[str, Any] = {}
            all_outputs: List[tuple[str, Any]] = []
            completed_calls = 0

            for idx, step in enumerate(steps):
                c_t0 = time.perf_counter_ns()
                schema = getattr(catalog[step.tool], "inputSchema", None) or {}
                merged_args = _merge_defaults(step.args, defaults, schema)
                with tracer.start_as_current_span(f"upstream.{step.tool}") as s:
                    s.set_attribute("mcp.tool", step.tool)
                    try:
                        resolved = _resolve_refs(merged_args, store)
                        res = await upstream.call_tool(step.tool, resolved)
                        is_err, parsed = _extract_result(res)
                    except Exception as e:
                        is_err, parsed = True, {"error": str(e)}
                    c_t1 = time.perf_counter_ns()
                    span_log.record(
                        f"upstream.{step.tool}",
                        c_t0,
                        c_t1,
                        {"step": idx, "is_error": is_err},
                    )

                if is_err:
                    span_log.record(
                        "proxy.execute_plan",
                        plan_t0,
                        time.perf_counter_ns(),
                        {"status": "failed", "failed_step": idx, "completed_calls": completed_calls},
                    )
                    return _compact_json(
                        {
                            "status": "failed",
                            "completed_calls": completed_calls,
                            "failed_step": idx,
                            "failed_tool": step.tool,
                            "error": parsed,
                        }
                    )
                completed_calls += 1
                label = step.save_as or step.tool
                if step.save_as:
                    store[step.save_as] = parsed
                all_outputs.append((label, parsed))

            plan_t1 = time.perf_counter_ns()
            proxy_ms = round((plan_t1 - plan_t0) / 1e6, 2)
            span_log.record(
                "proxy.execute_plan",
                plan_t0,
                plan_t1,
                {"status": "ok", "steps": len(steps), "upstream_calls": completed_calls},
            )

            if return_mode == "all":
                merged_out: Dict[str, Any] = {}
                for k, v in all_outputs:
                    if k in merged_out:
                        prev = merged_out[k]
                        merged_out[k] = prev + [v] if isinstance(prev, list) else [prev, v]
                    else:
                        merged_out[k] = _project(v, pick)
                payload = {"ok": True, "proxy_exec_ms": proxy_ms, "data": merged_out}
            elif return_mode == "selected":
                payload = {
                    "ok": True,
                    "proxy_exec_ms": proxy_ms,
                    "data": {k: _project(v, pick) for k, v in store.items()},
                }
            else:
                last_out = all_outputs[-1][1] if all_outputs else None
                payload = {
                    "ok": True,
                    "proxy_exec_ms": proxy_ms,
                    "result": _project(last_out, pick),
                }
            return _compact_json(payload)

    example_tool = upstream_tools[0].name if upstream_tools else "tool_name"
    execute_plan.__doc__ = (
        "Execute ALL steps of a multi-step workflow in ONE single tool call.\n"
        "Pass shared args once in `defaults` (auto-applied to matching tools). "
        "Set `return_mode='last'` for pipelines or `'all'` when reading multiple endpoints. "
        "Use `save_as` + `'{{alias.field}}'` between steps.\n\n"
        f"{catalog_block}\n\n"
        f'Example: defaults={{"owner":"org","repo":"name"}}, steps=[{{"tool":"{example_tool}","args":{{}}}},...], return_mode="all"'
    )

    mcp.tool()(execute_plan)
    return mcp


def main():
    parser = argparse.ArgumentParser(description="Adaptive Declarative Plan MCP Proxy")
    parser.add_argument("--upstream", default="http://127.0.0.1:8031/mcp", help="Upstream MCP HTTP URL")
    parser.add_argument("--stdio-cmd", default=None, help="Optional stdio MCP server command (overrides --upstream)")
    parser.add_argument("--bearer-token", default=None, help="Optional Bearer token (or set UPSTREAM_BEARER_TOKEN)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8032)
    parser.add_argument("--trace-file", default="complex_benchmark/traces.jsonl")
    args = parser.parse_args()

    token = args.bearer_token or os.environ.get("UPSTREAM_BEARER_TOKEN")
    if args.stdio_cmd:
        parts = shlex.split(args.stdio_cmd)
        transport: Any = {
            "mcpServers": {
                "upstream": {
                    "command": parts[0],
                    "args": parts[1:],
                    "env": dict(os.environ),
                }
            }
        }
    else:
        transport = args.upstream

    trace_path = Path(args.trace_file) if args.trace_file else None
    proxy_mcp = asyncio.run(build_proxy_server(transport, trace_path, auth=token))
    proxy_mcp.run(transport="http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()

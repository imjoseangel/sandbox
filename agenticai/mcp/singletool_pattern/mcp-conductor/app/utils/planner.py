import asyncio
import json
import re
import time
from typing import Any, Dict, List, Literal, Optional

from app.models import PlanStep
from app.utils.compressor import TTLCache, compact_json, project_keys
from app.utils.registry import MultiMCPRegistry, RegisteredTool
from app.utils.telemetry import (
    CACHE_HITS_TOTAL,
    PLANS_TOTAL,
    UPSTREAM_CALLS_TOTAL,
    VALIDATION_ERRORS_TOTAL,
    SpanLogger,
    tracer,
)

REF_EXACT_RE = re.compile(r"^\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}$")
REF_INLINE_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")


def lookup_path(store: Dict[str, Any], dotted: str) -> Any:
    cur: Any = store
    for p in dotted.split("."):
        if isinstance(cur, dict) and p in cur:
            cur = cur[p]
        elif isinstance(cur, list) and p.isdigit() and int(p) < len(cur):
            cur = cur[int(p)]
        else:
            raise KeyError(f"Reference '{dotted}' not found at '{p}'")
    return cur


def resolve_refs(obj: Any, store: Dict[str, Any]) -> Any:
    if isinstance(obj, str):
        m = REF_EXACT_RE.match(obj)
        if m:
            return lookup_path(store, m.group(1))
        if "{{" in obj:
            return REF_INLINE_RE.sub(
                lambda m: str(lookup_path(store, m.group(1))), obj
            )
        return obj
    if isinstance(obj, list):
        return [resolve_refs(v, store) for v in obj]
    if isinstance(obj, dict):
        return {k: resolve_refs(v, store) for k, v in obj.items()}
    return obj


def extract_result(res: Any) -> tuple[bool, Any]:
    is_err = bool(getattr(res, "is_error", False))
    content = getattr(res, "content", None) or []
    texts = [
        getattr(b, "text", "") for b in content if getattr(b, "text", None)
    ]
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


def merge_defaults(
    step_args: Dict[str, Any],
    defaults: Optional[Dict[str, Any]],
    tool_schema: Dict[str, Any],
) -> Dict[str, Any]:
    if not defaults:
        return dict(step_args)
    props = set(tool_schema.get("properties", {}).keys())
    merged = {k: v for k, v in defaults.items() if not props or k in props}
    merged.update(step_args)
    return merged


def preflight_validate(
    steps: List[PlanStep],
    tools: Dict[str, RegisteredTool],
    defaults: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    errors = []
    known_aliases: set[str] = set()
    for idx, step in enumerate(steps):
        rt = tools.get(step.tool)
        if not rt:
            errors.append(
                {
                    "step": idx,
                    "tool": step.tool,
                    "error": f"Unknown tool '{step.tool}'. Available: {sorted(tools.keys())}",
                }
            )
            continue
        required = set(rt.schema.get("required", []))
        props = set(rt.schema.get("properties", {}).keys())
        arg_map = merge_defaults(step.args, defaults, rt.schema)

        missing = sorted(required - set(arg_map.keys()))
        if missing:
            errors.append(
                {
                    "step": idx,
                    "tool": step.tool,
                    "error": f"Missing args: {missing}",
                }
            )
        unknown = sorted(set(arg_map.keys()) - props) if props else []
        if unknown:
            errors.append(
                {
                    "step": idx,
                    "tool": step.tool,
                    "error": f"Unknown args: {unknown}",
                }
            )
        for ref in REF_INLINE_RE.findall(json.dumps(arg_map)):
            root = ref.split(".")[0]
            if root not in known_aliases:
                errors.append(
                    {
                        "step": idx,
                        "tool": step.tool,
                        "error": f"Unknown ref '{{{{{ref}}}}}'",
                    }
                )
        if step.save_as:
            known_aliases.add(step.save_as)
    return errors


def build_execution_waves(
    steps: List[PlanStep], tools: Dict[str, RegisteredTool]
) -> List[List[tuple[int, PlanStep]]]:
    """
    Auto-DAG scheduler (zero schema overhead):
    - Consecutive steps that are `parallel_safe` AND have no unresolved
      `{{ref}}` dependency on another step in the current wave run together.
    - Any stateful step (`parallel_safe=False`) runs in its own ordered wave
      relative to other steps on the same stateful upstream.
    """
    waves: List[List[tuple[int, PlanStep]]] = []
    current_wave: List[tuple[int, PlanStep]] = []
    current_aliases: set[str] = set()
    stateful_upstreams_in_wave: set[str] = set()

    for idx, step in enumerate(steps):
        rt = tools[step.tool]
        refs = {
            r.split(".")[0]
            for r in REF_INLINE_RE.findall(json.dumps(step.args))
        }
        depends_on_current = bool(refs & current_aliases)
        conflicts_stateful = (
            not rt.parallel_safe
            and rt.upstream_name in stateful_upstreams_in_wave
        )

        if current_wave and (depends_on_current or conflicts_stateful):
            waves.append(current_wave)
            current_wave = []
            current_aliases = set()
            stateful_upstreams_in_wave = set()

        current_wave.append((idx, step))
        if step.save_as:
            current_aliases.add(step.save_as)
        if not rt.parallel_safe:
            stateful_upstreams_in_wave.add(rt.upstream_name)

    if current_wave:
        waves.append(current_wave)
    return waves


class PlanExecutor:
    def __init__(
        self,
        registry: MultiMCPRegistry,
        cache: TTLCache,
        span_log: SpanLogger,
    ):
        self.registry = registry
        self.cache = cache
        self.span_log = span_log

    async def execute(
        self,
        steps: List[PlanStep],
        defaults: Optional[Dict[str, Any]] = None,
        return_mode: Literal["last", "selected", "all"] = "last",
        pick: Optional[List[str]] = None,
    ) -> str:
        plan_t0 = time.perf_counter_ns()
        with tracer.start_as_current_span("gateway.execute_plan") as root:
            root.set_attribute("plan.step_count", len(steps))

            pf_t0 = time.perf_counter_ns()
            errors = preflight_validate(steps, self.registry.tools, defaults)
            self.span_log.record(
                "gateway.preflight_validate",
                pf_t0,
                time.perf_counter_ns(),
                {"step_count": len(steps), "error_count": len(errors)},
            )
            if errors:
                VALIDATION_ERRORS_TOTAL.inc(len(errors))
                PLANS_TOTAL.labels(status="validation_failed").inc()
                return compact_json(
                    {
                        "status": "validation_failed",
                        "executed_steps": 0,
                        "errors": errors,
                    }
                )

            store: Dict[str, Any] = {}
            all_outputs: List[tuple[str, Any]] = []
            completed_calls = 0
            waves = build_execution_waves(steps, self.registry.tools)

            for wave_idx, wave in enumerate(waves):
                async def _run_step(idx: int, st: PlanStep):
                    rt = self.registry.tools[st.tool]
                    merged = merge_defaults(st.args, defaults, rt.schema)
                    resolved = resolve_refs(merged, store)

                    if rt.cache_ttl_seconds > 0:
                        ckey = TTLCache.make_key(rt.qualified_name, resolved)
                        hit, cached_val = self.cache.get(ckey)
                        if hit:
                            CACHE_HITS_TOTAL.labels(
                                upstream=rt.upstream_name
                            ).inc()
                            return idx, st, rt, False, cached_val

                    c_t0 = time.perf_counter_ns()
                    with tracer.start_as_current_span(
                        f"upstream.{rt.qualified_name}"
                    ) as s:
                        s.set_attribute("mcp.upstream", rt.upstream_name)
                        s.set_attribute("mcp.tool", rt.raw_name)
                        try:
                            upstream = self.registry.upstreams[
                                rt.upstream_name
                            ]
                            res = await upstream.call_tool(
                                rt.raw_name, resolved
                            )
                            is_err, parsed = extract_result(res)
                        except Exception as e:
                            is_err, parsed = True, {"error": str(e)}
                        c_t1 = time.perf_counter_ns()
                        self.span_log.record(
                            f"upstream.{rt.qualified_name}",
                            c_t0,
                            c_t1,
                            {
                                "wave": wave_idx,
                                "step": idx,
                                "is_error": is_err,
                            },
                        )
                        UPSTREAM_CALLS_TOTAL.labels(
                            upstream=rt.upstream_name,
                            tool=rt.raw_name,
                            status="error" if is_err else "ok",
                        ).inc()
                        if not is_err and rt.cache_ttl_seconds > 0:
                            self.cache.set(
                                TTLCache.make_key(
                                    rt.qualified_name, resolved
                                ),
                                parsed,
                                rt.cache_ttl_seconds,
                            )
                        return idx, st, rt, is_err, parsed

                if len(wave) == 1:
                    results = [await _run_step(*wave[0])]
                else:
                    results = list(
                        await asyncio.gather(
                            *[_run_step(i, st) for i, st in wave]
                        )
                    )

                for idx, st, rt, is_err, parsed in results:
                    if is_err:
                        PLANS_TOTAL.labels(status="failed").inc()
                        self.span_log.record(
                            "gateway.execute_plan",
                            plan_t0,
                            time.perf_counter_ns(),
                            {
                                "status": "failed",
                                "failed_step": idx,
                                "completed_calls": completed_calls,
                            },
                        )
                        fail_payload: Dict[str, Any] = {
                            "status": "partial_failure"
                            if all_outputs
                            else "failed",
                            "completed_calls": completed_calls,
                            "failed_step": idx,
                            "failed_tool": st.tool,
                            "error": parsed,
                        }
                        if all_outputs:
                            partial: Dict[str, Any] = {}
                            for k, v in all_outputs:
                                partial[k] = project_keys(v, pick)
                            fail_payload["partial_data"] = partial
                        return compact_json(fail_payload)
                    completed_calls += 1
                    label = st.save_as or st.tool
                    if st.save_as:
                        store[st.save_as] = parsed
                    all_outputs.append((label, parsed))

            plan_t1 = time.perf_counter_ns()
            proxy_ms = round((plan_t1 - plan_t0) / 1e6, 2)
            PLANS_TOTAL.labels(status="ok").inc()
            self.span_log.record(
                "gateway.execute_plan",
                plan_t0,
                plan_t1,
                {
                    "status": "ok",
                    "steps": len(steps),
                    "waves": len(waves),
                    "upstream_calls": completed_calls,
                },
            )

            if return_mode == "all":
                merged_out: Dict[str, Any] = {}
                for k, v in all_outputs:
                    if k in merged_out:
                        prev = merged_out[k]
                        merged_out[k] = (
                            prev + [v]
                            if isinstance(prev, list)
                            else [prev, v]
                        )
                    else:
                        merged_out[k] = project_keys(v, pick)
                payload = {
                    "ok": True,
                    "proxy_exec_ms": proxy_ms,
                    "waves": len(waves),
                    "data": merged_out,
                }
            elif return_mode == "selected":
                payload = {
                    "ok": True,
                    "proxy_exec_ms": proxy_ms,
                    "waves": len(waves),
                    "data": {
                        k: project_keys(v, pick) for k, v in store.items()
                    },
                }
            else:
                last_out = all_outputs[-1][1] if all_outputs else None
                payload = {
                    "ok": True,
                    "proxy_exec_ms": proxy_ms,
                    "waves": len(waves),
                    "result": project_keys(last_out, pick),
                }
            return compact_json(payload)

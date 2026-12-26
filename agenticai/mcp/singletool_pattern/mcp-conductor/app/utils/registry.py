import asyncio
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx
from fastmcp import Client
from fastmcp.client.auth import BearerAuth
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.models import ConductorConfig, MCPServerEntry
from app.utils.auth_resolver import build_auth_provider
from app.utils.telemetry import SpanLogger

logger = logging.getLogger("mcp_conductor.registry")


def _format_type(schema: Dict[str, Any]) -> str:
    if "anyOf" in schema:
        parts = [
            _format_type(s) for s in schema["anyOf"] if s.get("type") != "null"
        ]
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


def _compact_signature(qualified_name: str, tool: Any) -> str:
    schema = (
        getattr(tool, "input_schema", None)
        or getattr(tool, "inputSchema", None)
        or {}
    )
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    params = []
    for name, pschema in props.items():
        ptype = _format_type(pschema)
        if name in required:
            params.append(f"{name}:{ptype}")
        else:
            default = json.dumps(pschema.get("default", None))
            params.append(f"{name}:{ptype}={default}")
    desc = (getattr(tool, "description", "") or "").strip()
    first_line = desc.splitlines()[0] if desc else ""
    sig = f"- {qualified_name}({', '.join(params)})"
    return f"{sig} — {first_line}" if first_line else sig


def _build_fastmcp_transport(name: str, entry: MCPServerEntry) -> Dict[str, Any]:
    """Translate standard mcpServers entry (including serverUrl/headers/stdio) into FastMCP MCPConfig dict."""
    url = entry.resolved_url()
    if entry.command:
        server_def: Dict[str, Any] = {
            "command": entry.command,
            "args": entry.args or [],
            "env": {**os.environ, **(entry.env or {})},
        }
    elif url:
        server_def = {"url": url}
        if entry.headers:
            server_def["headers"] = dict(entry.headers)
    else:
        raise ValueError(f"MCP server '{name}' has neither url/serverUrl nor command")
    return {"mcpServers": {name: server_def}}


class PersistentUpstream:
    """Loop-aware persistent FastMCP Client with semaphore, timeout, and reconnect."""

    def __init__(self, name: str, entry: MCPServerEntry):
        self.name = name
        self.cfg = entry
        self.auth_provider = build_auth_provider(entry)
        self.url = entry.resolved_url()
        self.transport = (
            None
            if (self.auth_provider is not None and self.url)
            else _build_fastmcp_transport(name, entry)
        )
        self._client: Optional[Client] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._lock: Optional[asyncio.Lock] = None
        self._sem: Optional[asyncio.Semaphore] = None
        self._use_sdk_http: bool = False

    def new_client(self) -> Client:
        if self.auth_provider is not None and self.url:
            return Client(self.url, auth=self.auth_provider)
        return Client(self.transport)

    async def _call_via_sdk_http(
        self, raw_tool_name: str, args: Dict[str, Any]
    ) -> Any:
        headers = dict(self.cfg.headers or {})
        if isinstance(self.auth_provider, BearerAuth):
            token = getattr(self.auth_provider, "token", None)
            if token:
                headers.setdefault("Authorization", f"Bearer {token}")
        async with httpx.AsyncClient(
            headers=headers, timeout=self.cfg.timeout_seconds
        ) as http_client:
            async with streamable_http_client(
                self.url, http_client=http_client
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    return await asyncio.wait_for(
                        session.call_tool(raw_tool_name, args),
                        timeout=self.cfg.timeout_seconds,
                    )

    def _get_sem(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        if self._sem is None or self._loop is not loop:
            self._sem = asyncio.Semaphore(max(1, self.cfg.max_concurrency))
        return self._sem

    async def get_client(self) -> Client:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._loop is not loop:
            self._lock = asyncio.Lock()
            self._sem = asyncio.Semaphore(max(1, self.cfg.max_concurrency))
            self._client = None
            self._loop = loop
        async with self._lock:
            if self._client is None:
                c = self.new_client()
                await c.__aenter__()
                self._client = c
            return self._client

    async def call_tool(self, raw_tool_name: str, args: Dict[str, Any]) -> Any:
        sem = self._get_sem()
        timeout = self.cfg.timeout_seconds
        async with sem:
            if self._use_sdk_http and self.url:
                return await self._call_via_sdk_http(raw_tool_name, args)
            if self.cfg.session_scope == "per_plan":
                async with self.new_client() as client:
                    return await asyncio.wait_for(
                        client.call_tool(
                            raw_tool_name, args, raise_on_error=False
                        ),
                        timeout=timeout,
                    )
            try:
                client = await self.get_client()
                return await asyncio.wait_for(
                    client.call_tool(
                        raw_tool_name, args, raise_on_error=False
                    ),
                    timeout=timeout,
                )
            except Exception as exc:
                if self.url and "Mcp-Param-" in str(exc):
                    self._use_sdk_http = True
                    return await self._call_via_sdk_http(raw_tool_name, args)
                if self._lock is not None:
                    async with self._lock:
                        if self._client is not None:
                            try:
                                await self._client.__aexit__(None, None, None)
                            except Exception:
                                pass
                            self._client = None
                client = await self.get_client()
                return await asyncio.wait_for(
                    client.call_tool(
                        raw_tool_name, args, raise_on_error=False
                    ),
                    timeout=timeout,
                )


@dataclass
class RegisteredTool:
    qualified_name: str
    upstream_name: str
    raw_name: str
    schema: Dict[str, Any]
    description: str
    signature: str
    parallel_safe: bool
    cache_ttl_seconds: int


class MultiMCPRegistry:
    """Discovers and namespaces tools across multiple upstream MCP servers."""

    def __init__(self, config: ConductorConfig, span_log: SpanLogger):
        self.config = config
        self.span_log = span_log
        self.upstreams: Dict[str, PersistentUpstream] = {}
        self.failed_upstreams: Dict[str, str] = {}
        self.tools: Dict[str, RegisteredTool] = {}

    async def discover_all(self) -> None:
        enabled = [
            (name, entry)
            for name, entry in self.config.mcpServers.items()
            if not entry.disabled
        ]
        if not enabled:
            return
        use_prefix = len(enabled) > 1
        disc_timeout = self.config.conductor.discovery_timeout_seconds

        async def _discover_one(name: str, entry: MCPServerEntry) -> None:
            t0 = time.perf_counter_ns()
            try:
                conn = PersistentUpstream(name, entry)
                async with conn.new_client() as c:
                    listed = await asyncio.wait_for(
                        c.list_tools(), timeout=disc_timeout
                    )
            except Exception as e:
                err_msg = f"{type(e).__name__}: {e}"
                logger.warning("Failed to discover MCP '%s': %s", name, err_msg)
                self.failed_upstreams[name] = err_msg
                return

            self.upstreams[name] = conn
            self.span_log.record(
                "conductor.discover_upstream",
                t0,
                time.perf_counter_ns(),
                {"upstream": name, "tool_count": len(listed)},
            )
            ttl = (
                entry.cache_ttl_seconds
                if entry.cache_ttl_seconds is not None
                else self.config.conductor.default_cache_ttl_seconds
            )
            for t in listed:
                qname = f"{name}.{t.name}" if use_prefix else t.name
                schema = (
                    getattr(t, "input_schema", None)
                    or getattr(t, "inputSchema", None)
                    or {}
                )
                self.tools[qname] = RegisteredTool(
                    qualified_name=qname,
                    upstream_name=name,
                    raw_name=t.name,
                    schema=schema,
                    description=(getattr(t, "description", "") or "").strip(),
                    signature=_compact_signature(qname, t),
                    parallel_safe=entry.parallel_safe,
                    cache_ttl_seconds=ttl if entry.parallel_safe else 0,
                )

        await asyncio.gather(*[_discover_one(n, e) for n, e in enabled])

    def search(self, query: str, limit: int = 10) -> List[str]:
        terms = [w.lower() for w in re.split(r"\W+", query) if w]
        scored = []
        for rt in self.tools.values():
            hay = f"{rt.qualified_name} {rt.description}".lower()
            score = sum(hay.count(term) for term in terms)
            scored.append((score, rt.signature))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [sig for _, sig in scored[:limit]]

    def all_signatures(self) -> List[str]:
        return [rt.signature for rt in self.tools.values()]

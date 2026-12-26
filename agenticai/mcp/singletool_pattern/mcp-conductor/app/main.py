import asyncio
import os
from pathlib import Path

import uvicorn
from fastmcp import FastMCP

from app.core.tools import build_tools_mcp
from app.routers.admin import build_admin_mcp
from app.routers.k8s_health import build_health_mcp
from app.routers.metrics import prometheus_metrics
from app.utils.compressor import TTLCache
from app.utils.config_store import read_config
from app.utils.planner import PlanExecutor
from app.utils.registry import MultiMCPRegistry
from app.utils.state import GatewayState
from app.utils.telemetry import SpanLogger


def create_app(config_path: str | None = None):
    cfg_path = config_path or os.environ.get(
        "CONDUCTOR_CONFIG", "mcp_servers.json"
    )
    config = read_config(cfg_path)
    trace_file = (
        os.environ.get("CONDUCTOR_TRACE_FILE") or config.conductor.trace_file
    )
    span_log = SpanLogger(Path(trace_file) if trace_file else None)

    registry = MultiMCPRegistry(config=config, span_log=span_log)
    if config.mcpServers:
        try:
            asyncio.run(registry.discover_all())
        except Exception:
            pass

    executor = PlanExecutor(
        registry=registry, cache=TTLCache(), span_log=span_log
    )
    state = GatewayState(
        config_path=cfg_path,
        span_log=span_log,
        registry=registry,
        executor=executor,
    )

    mcp = FastMCP(
        name="MCP Conductor",
        instructions=(
            "Enterprise multi-MCP conductor. Orchestrate multiple upstream "
            "MCP servers in a single execute_plan() call."
        ),
    )
    mcp.mount(build_tools_mcp(state))
    mcp.mount(build_health_mcp(state))
    mcp.mount(build_admin_mcp(state))

    http_app = mcp.http_app()
    prometheus_metrics(app=http_app)
    return http_app


app = create_app()


if __name__ == "__main__":
    host = os.environ.get("CONDUCTOR_HOST", "0.0.0.0")
    port = int(os.environ.get("CONDUCTOR_PORT", "8050"))
    uvicorn.run(app=app, host=host, port=port)

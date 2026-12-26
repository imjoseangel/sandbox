from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.models import LivenessCheck, ReadinessCheck
from app.utils.state import GatewayState


def build_health_mcp(state: GatewayState) -> FastMCP:
    health_mcp = FastMCP("K8sHealth")

    @health_mcp.custom_route(path="/healthz", methods=["GET"])
    async def liveness_check(request: Request) -> JSONResponse:
        return JSONResponse(LivenessCheck(status="OK").model_dump())

    @health_mcp.custom_route(path="/readyz", methods=["GET"])
    async def readiness_check(request: Request) -> JSONResponse:
        payload = ReadinessCheck(
            status="OK" if state.registry.tools else "DEGRADED",
            upstreams=sorted(state.registry.upstreams.keys()),
            failed_upstreams=state.registry.failed_upstreams,
            tool_count=len(state.registry.tools),
        )
        return JSONResponse(payload.model_dump())

    return health_mcp

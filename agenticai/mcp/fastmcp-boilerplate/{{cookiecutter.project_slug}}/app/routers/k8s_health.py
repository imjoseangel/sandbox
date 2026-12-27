from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.models import LivenessCheck, ReadinessCheck

mcp = FastMCP()


@mcp.custom_route(path="/healthz", methods=["GET"])
async def liveness_check(request: Request) -> JSONResponse:
    """
    Kubernetes liveness probe endpoint.

    Returns 200 OK if the application process is running and responsive.
    Used by Kubernetes to determine if the container is alive. If this probe fails,
    Kubernetes will restart the pod.
    """
    return JSONResponse(LivenessCheck(status="OK").model_dump())


@mcp.custom_route(path="/readyz", methods=["GET"])
async def readiness_check(request: Request) -> JSONResponse:
    """
    Kubernetes readiness probe endpoint.

    Returns 200 OK if the application is ready to accept traffic and handle requests.
    Used by Kubernetes to determine if the pod should receive traffic from the load balancer.
    If this probe fails, traffic is temporarily routed away from the pod until it recovers.
    """
    return JSONResponse(ReadinessCheck(status="OK").model_dump())

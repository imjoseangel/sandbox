import logging
import os
from contextlib import asynccontextmanager

import uvicorn
from fastmcp import FastMCP
from fastmcp.server.middleware.logging import StructuredLoggingMiddleware

from app.auth import jwks_http_client, verifier
from app.config import settings
from app.core import tools, tools_auth
from app.middleware.auth import AuthorizationMiddleware
from app.routers import k8s_health
from app.routers.metrics import prometheus_metrics

logger = logging.getLogger(__name__)

if not settings.AUTH_ENABLED:
    logger.warning(
        "AUTH_ENABLED is False: authentication and authorization are disabled."
    )

transport_auth = (
    verifier
    if (settings.AUTH_ENABLED and settings.AUTH_REQUIRE_TRANSPORT_TOKEN)
    else None
)


@asynccontextmanager
async def lifespan(_server: FastMCP):
    yield
    await jwks_http_client.aclose()


mcp = FastMCP(
    name="Random User Generator",
    instructions=(
        "This server provides tools, resources, and prompts to query sample "
        "user records and invoke protected operations. Use "
        "get_users_from(country_code, quantity), "
        "get_users_older_than(age, quantity), and "
        "get_users_with_gender(gender, quantity) for public read-only "
        "queries, users://countries for available country codes, and "
        "protected_tool(data) for group-authorized writes."
    ),
    auth=transport_auth,
    lifespan=lifespan,
    mask_error_details=True,
)

mcp.add_middleware(StructuredLoggingMiddleware(include_payloads=False))
mcp.add_middleware(AuthorizationMiddleware(verifier=verifier))

mcp.mount(tools.mcp)
mcp.mount(tools_auth.mcp)
mcp.mount(k8s_health.mcp)

# Uvicorn ASGI application (stateless by default for horizontal scaling)
stateless_http = os.getenv("FASTMCP_STATELESS_HTTP", "true").lower() == "true"
app = mcp.http_app(stateless_http=stateless_http)
prometheus_metrics(app=app)


if __name__ == "__main__":
    uvicorn.run(app=app, host="0.0.0.0", port=8000)

import os

import uvicorn
from fastmcp import FastMCP
from fastmcp.server.middleware.logging import StructuredLoggingMiddleware

from app.core import tools
from app.routers import k8s_health
from app.routers.metrics import prometheus_metrics

mcp = FastMCP(
    name="Random User Generator",
    instructions=(
        "This server provides read-only tools, resources, and prompts to "
        "query sample user records. Use get_users_from(country_code, "
        "quantity), get_users_older_than(age, quantity), and "
        "get_users_with_gender(gender, quantity) to search users, or read "
        "users://countries to see available country codes."
    ),
    mask_error_details=True,
)

mcp.add_middleware(StructuredLoggingMiddleware(include_payloads=False))

mcp.mount(tools.mcp)
mcp.mount(k8s_health.mcp)

# Uvicorn ASGI application (stateless by default for horizontal scaling)
stateless_http = os.getenv("FASTMCP_STATELESS_HTTP", "true").lower() == "true"
app = mcp.http_app(stateless_http=stateless_http)
prometheus_metrics(app=app)


if __name__ == "__main__":
    uvicorn.run(app=app, host="0.0.0.0", port=8000)

from fastmcp import FastMCP
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.models import MCPServerEntry, MCPServerUpdate
from app.utils import config_store
from app.utils.state import GatewayState


async def _reload_safe(state: GatewayState) -> dict:
    try:
        return await state.reload()
    except Exception as e:
        return {"status": "error", "error": str(e)}


def build_admin_mcp(state: GatewayState) -> FastMCP:
    admin_mcp = FastMCP("ConductorAdmin")

    @admin_mcp.custom_route(path="/admin/reload", methods=["POST"])
    async def reload_conductor(request: Request) -> JSONResponse:
        res = await _reload_safe(state)
        code = 200 if res.get("status") == "reloaded" else 500
        return JSONResponse(res, status_code=code)

    @admin_mcp.custom_route(path="/admin/tools", methods=["GET"])
    async def list_registered_tools(request: Request) -> JSONResponse:
        return JSONResponse(
            {
                "upstreams": sorted(state.registry.upstreams.keys()),
                "failed_upstreams": state.registry.failed_upstreams,
                "tool_count": len(state.registry.tools),
                "tools": sorted(state.registry.tools.keys()),
            }
        )

    @admin_mcp.custom_route(path="/mcps", methods=["GET"])
    async def list_mcps(request: Request) -> JSONResponse:
        servers = config_store.fetch_all(state.config_path)
        return JSONResponse(
            {
                "mcpServers": {
                    k: v.model_dump(exclude_none=True)
                    for k, v in servers.items()
                }
            }
        )

    @admin_mcp.custom_route(path="/mcps/{name}", methods=["GET"])
    async def get_mcp(request: Request) -> JSONResponse:
        name = request.path_params["name"]
        try:
            item = config_store.fetch_by_name(name, state.config_path)
            return JSONResponse(
                {name: item.model_dump(exclude_none=True)}
            )
        except config_store.StoreError as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status_code)

    @admin_mcp.custom_route(path="/mcps/{name}", methods=["POST"])
    async def register_mcp(request: Request) -> JSONResponse:
        name = request.path_params["name"]
        try:
            body = await request.json()
            entry = MCPServerEntry.model_validate(body)
            saved = config_store.insert(name, entry, state.config_path)
        except ValidationError as e:
            return JSONResponse({"detail": e.errors()}, status_code=422)
        except config_store.StoreError as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status_code)
        reload_res = await _reload_safe(state)
        return JSONResponse(
            {
                "name": name,
                "server": saved.model_dump(exclude_none=True),
                "reload": reload_res,
            },
            status_code=201,
        )

    @admin_mcp.custom_route(path="/mcps/{name}", methods=["PUT"])
    async def update_mcp(request: Request) -> JSONResponse:
        name = request.path_params["name"]
        try:
            body = await request.json()
            patch = MCPServerUpdate.model_validate(body)
            saved = config_store.update(name, patch, state.config_path)
        except ValidationError as e:
            return JSONResponse({"detail": e.errors()}, status_code=422)
        except config_store.StoreError as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status_code)
        reload_res = await _reload_safe(state)
        return JSONResponse(
            {
                "name": name,
                "server": saved.model_dump(exclude_none=True),
                "reload": reload_res,
            }
        )

    @admin_mcp.custom_route(path="/mcps/{name}", methods=["DELETE"])
    async def delete_mcp(request: Request) -> JSONResponse:
        name = request.path_params["name"]
        try:
            deleted = config_store.remove(name, state.config_path)
        except config_store.StoreError as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status_code)
        reload_res = await _reload_safe(state)
        return JSONResponse({"deleted": deleted, "reload": reload_res})

    return admin_mcp

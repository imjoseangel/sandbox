from typing import Any, Dict, List, Literal, Optional

from fastmcp import FastMCP

from app.models import PlanStep
from app.utils.state import GatewayState


def _render_plan_doc(state: GatewayState) -> str:
    signatures = state.registry.all_signatures()
    inline = (
        len(signatures)
        <= state.registry.config.conductor.inline_catalog_threshold
    )
    catalog_block = (
        "Available upstream tools:\n" + "\n".join(signatures)
        if inline
        else (
            f"MCP Conductor manages {len(signatures)} upstream tools. "
            "Call discover_tools(query) first to inspect signatures."
        )
    )
    example_tool = next(iter(state.registry.tools.keys()), "server.tool")
    return (
        "Execute ALL steps across one or more upstream MCP servers in ONE "
        "tool call.\n"
        "Pass shared args once in `defaults` (auto-applied to matching tools)."
        " Independent read steps run in parallel automatically.\n"
        "Set `return_mode='last'` for pipelines or `'all'` when reading "
        "multiple endpoints. Use `save_as` + `'{{alias.field}}'` between "
        "dependent steps.\n\n"
        f"{catalog_block}\n\n"
        f'Example: steps=[{{"tool":"{example_tool}","args":{{}}}},...], '
        'return_mode="all"'
    )


def build_tools_mcp(state: GatewayState) -> FastMCP:
    tools_mcp = FastMCP("ConductorTools")
    inline = (
        len(state.registry.tools)
        <= state.registry.config.conductor.inline_catalog_threshold
    )

    if not inline:

        @tools_mcp.tool()
        def discover_tools(query: str, limit: int = 10) -> str:
            """Search upstream MCP tools by keyword and return compact signatures."""
            return "\n".join(state.registry.search(query, limit=limit))

    async def execute_plan(
        steps: List[PlanStep],
        defaults: Optional[Dict[str, Any]] = None,
        return_mode: Literal["last", "selected", "all"] = "last",
        pick: Optional[List[str]] = None,
    ) -> str:
        return await state.executor.execute(
            steps=steps,
            defaults=defaults,
            return_mode=return_mode,
            pick=pick,
        )

    execute_plan.__doc__ = _render_plan_doc(state)
    registered = tools_mcp.tool()(execute_plan)

    def _refresh_tool_doc() -> None:
        new_doc = _render_plan_doc(state)
        execute_plan.__doc__ = new_doc
        if hasattr(registered, "description"):
            registered.description = new_doc

    state.on_reload = _refresh_tool_doc
    return tools_mcp

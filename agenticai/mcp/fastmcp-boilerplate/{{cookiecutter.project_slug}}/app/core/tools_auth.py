from datetime import UTC, datetime
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

mcp = FastMCP("ProtectedTools")


@mcp.tool(
    tags={"requires_group:Writers"},
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    },
)
def protected_tool(
    data: Annotated[
        str,
        Field(
            min_length=1,
            description="Payload string to record in the protected operation.",
        ),
    ],
) -> dict[str, bool | str]:
    """Execute a protected operation requiring membership in the 'Writers' group.

    Returns a confirmation object with the submitted data and a UTC ISO-8601
    timestamp. Callers without the 'Writers' group receive an access-denied
    tool error.
    """
    return {
        "success": True,
        "data": data,
        "timestamp": datetime.now(UTC).isoformat(),
    }

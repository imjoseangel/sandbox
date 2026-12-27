import json
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from app.db import RandomUserClient
from app.models import UserSearchResult, UserSummary
from app.utils import COUNTRIES
from app.utils.models import UserGender

mcp = FastMCP("Users")

_READ_ONLY_ANNOTATIONS = {
    "readOnlyHint": True,
    "idempotentHint": True,
    "openWorldHint": False,
}


def _build_search_result(
    records: list[dict], total_matches: int
) -> UserSearchResult:
    users = [UserSummary.model_validate(user) for user in records]
    return UserSearchResult(
        users=users,
        count=len(users),
        total_matches=total_matches,
        has_more=total_matches > len(users),
    )


@mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
async def get_users_from(
    country_code: Annotated[
        str,
        Field(
            min_length=2,
            max_length=2,
            description=(
                "2-letter ISO 3166-1 Alpha-2 country code (e.g. 'ES', 'US')."
            ),
        ),
    ],
    quantity: Annotated[
        int,
        Field(
            ge=1,
            le=100,
            description="Maximum number of matching users to return (1-100).",
        ),
    ] = 5,
) -> UserSearchResult:
    """Return sample users belonging to a given ISO Alpha-2 country code.

    Does not modify server state. The response includes total_matches and
    has_more so callers know whether additional matching users exist.
    """
    if not country_code.isalpha():
        raise ToolError(
            "Invalid country_code: expected a 2-letter alphabetic ISO "
            "Alpha-2 code (e.g. 'ES')."
        )

    client = RandomUserClient(quantity=quantity, country_code=country_code)
    records, total_matches = client.fetch_users_by_country()
    return _build_search_result(records, total_matches)


@mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
async def get_users_older_than(
    age: Annotated[
        int,
        Field(
            ge=0,
            le=150,
            description="Strict minimum age in years (returns users > age).",
        ),
    ],
    quantity: Annotated[
        int,
        Field(
            ge=1,
            le=100,
            description="Maximum number of matching users to return (1-100).",
        ),
    ] = 5,
) -> UserSearchResult:
    """Return sample users strictly older than the given age in years.

    Does not modify server state. The response includes total_matches and
    has_more so callers know whether additional matching users exist.
    """
    client = RandomUserClient(quantity=quantity, age=age)
    records, total_matches = client.fetch_users_by_age()
    return _build_search_result(records, total_matches)


@mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
async def get_users_with_gender(
    gender: Annotated[
        UserGender,
        Field(description="Gender to filter users by ('female' or 'male')."),
    ],
    quantity: Annotated[
        int,
        Field(
            ge=1,
            le=100,
            description="Maximum number of matching users to return (1-100).",
        ),
    ] = 5,
) -> UserSearchResult:
    """Return sample users matching the specified gender.

    Does not modify server state. The response includes total_matches and
    has_more so callers know whether additional matching users exist.
    """
    client = RandomUserClient(quantity=quantity, gender=gender.value)
    records, total_matches = client.fetch_users_by_gender()
    return _build_search_result(records, total_matches)


@mcp.resource(
    "users://countries",
    mime_type="application/json",
    description="List of supported ISO 3166-1 Alpha-2 country codes.",
)
def supported_countries() -> str:
    """Return the supported ISO Alpha-2 country codes as JSON."""
    return json.dumps({"countries": COUNTRIES})


@mcp.prompt(
    description=(
        "Generate a structured prompt to summarize users for a country code."
    )
)
def summarize_country_users(country_code: str, quantity: int = 5) -> str:
    """Build a prompt instructing the assistant to query and summarize users."""
    return (
        f"Call get_users_from(country_code='{country_code.upper()}', "
        f"quantity={quantity}) and summarize the returned users, noting "
        "whether more matches are available via has_more."
    )

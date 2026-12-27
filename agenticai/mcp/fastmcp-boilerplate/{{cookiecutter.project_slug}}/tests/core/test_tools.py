import json

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from mcp.types import TextContent, TextResourceContents

from app.core.tools import mcp
from app.utils.models import UserGender


@pytest.fixture
async def tools_client():
    async with Client(mcp) as client:
        yield client


async def test_get_users_from_tool(tools_client: Client):
    result = await tools_client.call_tool(
        "get_users_from", {"country_code": "ES"}
    )

    assert not result.is_error
    assert result.data.count == 5
    assert result.data.total_matches >= 5
    assert result.data.has_more is (
        result.data.total_matches > result.data.count
    )
    assert all(user.country_code == "ES" for user in result.data.users)


async def test_get_users_from_with_quantity_tool(tools_client: Client):
    result = await tools_client.call_tool(
        "get_users_from", {"country_code": "ES", "quantity": 3}
    )

    assert not result.is_error
    assert result.data.count == 3
    assert all(user.country_code == "ES" for user in result.data.users)


async def test_get_users_from_invalid_country_code(tools_client: Client):
    with pytest.raises(ToolError, match="Invalid country_code"):
        await tools_client.call_tool("get_users_from", {"country_code": "12"})

    result = await tools_client.call_tool(
        "get_users_from",
        {"country_code": "12"},
        raise_on_error=False,
    )
    assert result.is_error


async def test_get_users_older_than_tool(tools_client: Client):
    age = 18
    result = await tools_client.call_tool("get_users_older_than", {"age": age})

    assert not result.is_error
    assert result.data.count == 5
    assert all(user.age > age for user in result.data.users)


async def test_get_users_with_gender_tool(tools_client: Client):
    result = await tools_client.call_tool(
        "get_users_with_gender", {"gender": UserGender.FEMALE}
    )

    assert not result.is_error
    assert result.data.count == 5
    assert all(user.gender == UserGender.FEMALE for user in result.data.users)


async def test_supported_countries_resource(tools_client: Client):
    resources = await tools_client.list_resources()
    assert "users://countries" in {str(r.uri) for r in resources}

    contents = await tools_client.read_resource("users://countries")
    assert isinstance(contents[0], TextResourceContents)
    payload = json.loads(contents[0].text)
    assert "ES" in payload["countries"]


async def test_summarize_country_users_prompt(tools_client: Client):
    prompts = await tools_client.list_prompts()
    assert "summarize_country_users" in {p.name for p in prompts}

    result = await tools_client.get_prompt(
        "summarize_country_users", {"country_code": "es", "quantity": 3}
    )
    content = result.messages[0].content
    assert isinstance(content, TextContent)
    assert "country_code='ES'" in content.text
    assert "quantity=3" in content.text

import pytest
from fastmcp import Client
from starlette.testclient import TestClient

from app.main import app, mcp


@pytest.fixture
async def main_mcp_client():
    async with Client(mcp) as client:
        yield client


async def test_composed_server_tools_and_schemas(main_mcp_client: Client):
    tools = await main_mcp_client.list_tools()
    tools_by_name = {tool.name: tool for tool in tools}

{%- if cookiecutter.use_authentication == 'y' %}
    assert set(tools_by_name) == {
        "get_users_from",
        "get_users_older_than",
        "get_users_with_gender",
        "protected_tool",
    }
{%- else %}
    assert set(tools_by_name) == {
        "get_users_from",
        "get_users_older_than",
        "get_users_with_gender",
    }
{%- endif %}

    country_tool = tools_by_name["get_users_from"]
    assert country_tool.annotations is not None
    assert country_tool.annotations.read_only_hint is True
    country_props = country_tool.input_schema["properties"]
    assert country_props["quantity"]["type"] == "integer"
    assert country_props["quantity"]["minimum"] == 1
    assert "country_code" in country_tool.input_schema["required"]

    gender_tool = tools_by_name["get_users_with_gender"]
    gender_schema = gender_tool.input_schema
    gender_prop = gender_schema["properties"]["gender"]
    if "$ref" in gender_prop:
        ref_name = gender_prop["$ref"].split("/")[-1]
        enum_values = gender_schema["$defs"][ref_name]["enum"]
    else:
        enum_values = gender_prop["enum"]
    assert set(enum_values) == {"female", "male"}


async def test_composed_server_call_tool(main_mcp_client: Client):
    result = await main_mcp_client.call_tool(
        "get_users_from", {"country_code": "ES", "quantity": 2}
    )

    assert not result.is_error
    assert result.data is not None
    assert result.data.count == 2
    assert all(u.country_code == "ES" for u in result.data.users)


def test_stateless_http_asgi_app_health_and_mcp_initialize():
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1.0.0"},
        },
    }
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    with TestClient(app) as http_client:
        health = http_client.get("/healthz")
        assert health.status_code == 200
        assert health.json() == {"status": "OK"}

        init_resp = http_client.post("/mcp", headers=headers, json=payload)
        assert init_resp.status_code == 200
        # Stateless mode does not assign a server-side session ID
        assert "mcp-session-id" not in {k.lower() for k in init_resp.headers}

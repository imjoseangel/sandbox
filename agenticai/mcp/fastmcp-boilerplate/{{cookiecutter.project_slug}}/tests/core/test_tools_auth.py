from unittest.mock import AsyncMock, patch

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import McpError, ToolError
from fastmcp.server.auth import AccessToken

from app.auth import verifier
from app.config import settings
from app.main import mcp
from app.middleware.auth import AuthorizationMiddleware


async def test_protected_tool_remains_visible_without_token():
    async with Client(mcp) as client:
        tools = await client.list_tools()
        assert "protected_tool" in {tool.name for tool in tools}


async def test_public_tool_callable_without_token():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "get_users_from", {"country_code": "ES", "quantity": 1}
        )
        assert not result.is_error
        assert result.data.count == 1


async def test_protected_tool_requires_bearer_token():
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="Authentication required"):
            await client.call_tool("protected_tool", {"data": "hello"})


async def test_protected_tool_rejects_invalid_bearer_token():
    with (
        patch(
            "app.middleware.auth.get_http_headers",
            return_value={"authorization": "Bearer invalid-jwt"},
        ),
        patch.object(
            verifier,
            "verify_token",
            new=AsyncMock(return_value=None),
        ),
    ):
        async with Client(mcp) as client:
            with pytest.raises(ToolError, match="invalid or expired token"):
                await client.call_tool("protected_tool", {"data": "hello"})


async def test_protected_tool_denied_without_writers_group():
    reader_token = AccessToken(
        token="valid-token",
        client_id="user-123",
        scopes=["read"],
        claims={"groups": [], "roles": []},
        expires_at=None,
    )
    with patch(
        "app.middleware.auth.get_access_token", return_value=reader_token
    ):
        async with Client(mcp) as client:
            with pytest.raises(ToolError, match="requires group 'Writers'"):
                await client.call_tool("protected_tool", {"data": "hello"})


async def test_protected_tool_allowed_for_writers_group():
    group_id = next(iter(settings.GROUP_NAMES))
    writer_token = AccessToken(
        token="valid-token",
        client_id="user-123",
        scopes=["read", "write"],
        claims={"groups": [group_id], "roles": []},
        expires_at=None,
    )
    with patch(
        "app.middleware.auth.get_access_token", return_value=writer_token
    ):
        async with Client(mcp) as client:
            result = await client.call_tool(
                "protected_tool", {"data": "hello"}
            )
            assert not result.is_error
            assert result.data["success"] is True
            assert result.data["data"] == "hello"


async def test_auth_can_be_deactivated_via_settings(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    async with Client(mcp) as client:
        result = await client.call_tool("protected_tool", {"data": "bypassed"})
        assert not result.is_error
        assert result.data["success"] is True
        assert result.data["data"] == "bypassed"


async def test_role_and_scope_authorization_on_resource_and_prompt():
    server = FastMCP("AuthPrimitivesTest")
    server.add_middleware(AuthorizationMiddleware(verifier=verifier))

    @server.resource("secret://audit", tags={"requires_role:Admin"})
    def audit_resource() -> str:
        return "audit-data"

    @server.prompt(tags={"requires_scope:reports:read"})
    def report_prompt() -> str:
        return "Generate quarterly report."

    low_priv_token = AccessToken(
        token="valid-token",
        client_id="user-1",
        scopes=["read"],
        claims={"groups": [], "roles": ["Reader"]},
        expires_at=None,
    )
    high_priv_token = AccessToken(
        token="valid-token",
        client_id="admin-1",
        scopes=["read", "reports:read"],
        claims={"groups": [], "roles": ["Admin"]},
        expires_at=None,
    )

    with patch(
        "app.middleware.auth.get_access_token", return_value=low_priv_token
    ):
        async with Client(server) as client:
            # Both remain visible for catalog discovery
            resources = await client.list_resources()
            prompts = await client.list_prompts()
            assert "secret://audit" in {str(r.uri) for r in resources}
            assert "report_prompt" in {p.name for p in prompts}

            with pytest.raises(McpError, match="requires role 'Admin'"):
                await client.read_resource("secret://audit")
            with pytest.raises(
                McpError, match="requires scope 'reports:read'"
            ):
                await client.get_prompt("report_prompt")

    with patch(
        "app.middleware.auth.get_access_token", return_value=high_priv_token
    ):
        async with Client(server) as client:
            contents = await client.read_resource("secret://audit")
            assert len(contents) == 1
            prompt_result = await client.get_prompt("report_prompt")
            assert len(prompt_result.messages) == 1

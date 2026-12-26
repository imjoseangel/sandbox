import pytest
from fastmcp.client.auth import (
    BearerAuth,
    ClientCredentialsOAuthProvider,
    OAuth,
)

from app.models import AuthConfig, MCPServerEntry
from app.utils.auth_resolver import build_auth_provider


def test_bearer_env_auth(monkeypatch):
    monkeypatch.setenv("TEST_GH_TOKEN", "ghp_dummy")
    entry = MCPServerEntry(
        serverUrl="https://api.githubcopilot.com/mcp/",
        auth=AuthConfig(type="bearer_env", env="TEST_GH_TOKEN"),
    )
    provider = build_auth_provider(entry)
    assert isinstance(provider, BearerAuth)


def test_bearer_env_missing_raises(monkeypatch):
    monkeypatch.delenv("MISSING_TOKEN_VAR", raising=False)
    entry = MCPServerEntry(
        url="https://example.com/mcp",
        auth=AuthConfig(type="bearer_env", env="MISSING_TOKEN_VAR"),
    )
    with pytest.raises(ValueError, match="MISSING_TOKEN_VAR"):
        build_auth_provider(entry)


def test_client_credentials_auth(monkeypatch):
    monkeypatch.setenv("ERP_CID", "cid_123")
    monkeypatch.setenv("ERP_CSEC", "csec_456")
    entry = MCPServerEntry(
        url="https://erp.internal/mcp",
        auth=AuthConfig(
            type="client_credentials",
            client_id_env="ERP_CID",
            client_secret_env="ERP_CSEC",
            scopes=["read:data"],
        ),
    )
    provider = build_auth_provider(entry)
    assert isinstance(provider, ClientCredentialsOAuthProvider)


def test_interactive_oauth_provider():
    entry = MCPServerEntry(
        url="https://mcp.miro.com/",
        auth=AuthConfig(type="oauth", scopes=["boards:read"]),
    )
    provider = build_auth_provider(entry)
    assert isinstance(provider, OAuth)

import os
from typing import Any, Optional

from fastmcp.client.auth import (
    BearerAuth,
    ClientCredentialsOAuthProvider,
    OAuth,
)

from app.models import MCPServerEntry


def _require_env(var_name: Optional[str], field: str) -> str:
    if not var_name:
        raise ValueError(f"Auth config missing required field '{field}'")
    val = os.environ.get(var_name)
    if not val:
        raise ValueError(
            f"Environment variable '{var_name}' (for '{field}') is not set"
        )
    return val


def build_auth_provider(entry: MCPServerEntry) -> Optional[Any]:
    """Build a FastMCP client auth provider from an MCPServerEntry.auth block."""
    if not entry.auth:
        return None

    cfg = entry.auth
    url = entry.resolved_url()

    if cfg.type == "bearer_env":
        token = _require_env(cfg.env, "env")
        return BearerAuth(token=token)

    if cfg.type == "client_credentials":
        client_id = _require_env(cfg.client_id_env, "client_id_env")
        client_secret = _require_env(cfg.client_secret_env, "client_secret_env")
        return ClientCredentialsOAuthProvider(
            mcp_url=url,
            client_id=client_id,
            client_secret=client_secret,
            scopes=cfg.scopes,
            issuer=cfg.issuer,
        )

    if cfg.type == "oauth":
        client_id = (
            os.environ.get(cfg.client_id_env) if cfg.client_id_env else None
        )
        client_secret = (
            os.environ.get(cfg.client_secret_env)
            if cfg.client_secret_env
            else None
        )
        return OAuth(
            mcp_url=url,
            scopes=cfg.scopes,
            client_id=client_id,
            client_secret=client_secret,
            issuer=cfg.issuer,
            callback_port=cfg.callback_port,
        )

    raise ValueError(f"Unsupported auth type: {cfg.type}")

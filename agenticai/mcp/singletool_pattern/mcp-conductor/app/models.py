from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class LivenessCheck(BaseModel):
    status: str = Field(
        default="OK", description="Returns the liveness state of the API."
    )


class ReadinessCheck(BaseModel):
    status: str = Field(
        default="OK", description="Returns the readiness state of the API."
    )
    upstreams: List[str] = Field(default_factory=list)
    failed_upstreams: Dict[str, str] = Field(default_factory=dict)
    tool_count: int = 0


class AuthConfig(BaseModel):
    """Upstream MCP auth configuration (reads secrets from env vars, never JSON)."""

    type: Literal["bearer_env", "client_credentials", "oauth"]
    env: Optional[str] = None
    client_id_env: Optional[str] = None
    client_secret_env: Optional[str] = None
    scopes: Optional[List[str]] = None
    issuer: Optional[str] = None
    callback_port: Optional[int] = None


class MCPServerEntry(BaseModel):
    """Standard mcpServers entry (Claude/Cursor/Antigravity JSON) + optional Conductor tuning."""

    url: Optional[str] = None
    serverUrl: Optional[str] = None
    headers: Optional[Dict[str, str]] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    disabled: bool = False
    auth: Optional[AuthConfig] = None
    # Optional MCP Conductor tuning
    parallel_safe: bool = True
    session_scope: Literal["shared", "per_plan"] = "shared"
    max_concurrency: int = Field(default=10, ge=1)
    timeout_seconds: float = Field(default=30.0, gt=0)
    cache_ttl_seconds: Optional[int] = Field(default=None, ge=0)

    def resolved_url(self) -> Optional[str]:
        return self.url or self.serverUrl


class MCPServerUpdate(BaseModel):
    url: Optional[str] = None
    serverUrl: Optional[str] = None
    headers: Optional[Dict[str, str]] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    disabled: Optional[bool] = None
    auth: Optional[AuthConfig] = None
    parallel_safe: Optional[bool] = None
    session_scope: Optional[Literal["shared", "per_plan"]] = None
    max_concurrency: Optional[int] = Field(default=None, ge=1)
    timeout_seconds: Optional[float] = Field(default=None, gt=0)
    cache_ttl_seconds: Optional[int] = Field(default=None, ge=0)


class ConductorSettings(BaseModel):
    inline_catalog_threshold: int = 50
    default_cache_ttl_seconds: int = 0
    discovery_timeout_seconds: float = 15.0
    trace_file: Optional[str] = None


class ConductorConfig(BaseModel):
    conductor: ConductorSettings = Field(default_factory=ConductorSettings)
    mcpServers: Dict[str, MCPServerEntry] = Field(default_factory=dict)


class PlanStep(BaseModel):
    tool: str
    args: Dict[str, Any] = Field(default_factory=dict)
    save_as: Optional[str] = None

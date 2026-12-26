import json
from pathlib import Path
from typing import Dict

from app.models import ConductorConfig, MCPServerEntry, MCPServerUpdate


class StoreError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def read_config(config_path: str) -> ConductorConfig:
    path = Path(config_path)
    if not path.exists():
        return ConductorConfig()
    raw = json.loads(path.read_text(encoding="utf-8")) or {}
    return ConductorConfig.model_validate(raw)


def write_config(config_path: str, cfg: ConductorConfig) -> None:
    path = Path(config_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    data = cfg.model_dump(exclude_none=True)
    tmp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def fetch_all(config_path: str) -> Dict[str, MCPServerEntry]:
    return read_config(config_path).mcpServers


def fetch_by_name(name: str, config_path: str) -> MCPServerEntry:
    servers = read_config(config_path).mcpServers
    if name not in servers:
        raise StoreError(404, f"MCP server '{name}' not found")
    return servers[name]


def insert(
    name: str, entry: MCPServerEntry, config_path: str
) -> MCPServerEntry:
    if not entry.resolved_url() and not entry.command:
        raise StoreError(
            422, "Provide 'url'/'serverUrl' (HTTP) or 'command' (stdio)"
        )
    cfg = read_config(config_path)
    if name in cfg.mcpServers:
        raise StoreError(409, f"MCP server '{name}' already exists")
    cfg.mcpServers[name] = entry
    write_config(config_path, cfg)
    return entry


def update(
    name: str, patch: MCPServerUpdate, config_path: str
) -> MCPServerEntry:
    cfg = read_config(config_path)
    if name not in cfg.mcpServers:
        raise StoreError(404, f"MCP server '{name}' not found")
    updated = cfg.mcpServers[name].model_copy(
        update=patch.model_dump(exclude_unset=True)
    )
    cfg.mcpServers[name] = updated
    write_config(config_path, cfg)
    return updated


def remove(name: str, config_path: str) -> str:
    cfg = read_config(config_path)
    if name not in cfg.mcpServers:
        raise StoreError(404, f"MCP server '{name}' not found")
    del cfg.mcpServers[name]
    write_config(config_path, cfg)
    return name

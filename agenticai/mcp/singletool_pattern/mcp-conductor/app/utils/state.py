from dataclasses import dataclass
from typing import Callable, Optional

from app.utils.compressor import TTLCache
from app.utils.config_store import read_config
from app.utils.planner import PlanExecutor
from app.utils.registry import MultiMCPRegistry
from app.utils.telemetry import SpanLogger


@dataclass
class GatewayState:
    config_path: str
    span_log: SpanLogger
    registry: MultiMCPRegistry
    executor: PlanExecutor
    on_reload: Optional[Callable[[], None]] = None

    async def reload(self) -> dict:
        new_cfg = read_config(self.config_path)
        new_reg = MultiMCPRegistry(config=new_cfg, span_log=self.span_log)
        await new_reg.discover_all()
        new_exec = PlanExecutor(
            registry=new_reg, cache=TTLCache(), span_log=self.span_log
        )
        # Atomic swap — in-flight plans finish on their previous snapshot
        self.registry = new_reg
        self.executor = new_exec
        if self.on_reload:
            self.on_reload()
        return {
            "status": "reloaded",
            "upstreams": sorted(new_reg.upstreams.keys()),
            "failed_upstreams": new_reg.failed_upstreams,
            "tool_count": len(new_reg.tools),
        }

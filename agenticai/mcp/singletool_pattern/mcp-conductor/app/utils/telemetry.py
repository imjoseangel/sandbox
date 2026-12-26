import json
from pathlib import Path
from typing import Any, Dict, Optional

from opentelemetry import trace
from prometheus_client import Counter

tracer = trace.get_tracer("mcp_conductor")

PLANS_TOTAL = Counter(
    "mcp_conductor_plans_total",
    "Total plans executed by status",
    ["status"],
)
UPSTREAM_CALLS_TOTAL = Counter(
    "mcp_conductor_upstream_calls_total",
    "Total upstream MCP tool calls",
    ["upstream", "tool", "status"],
)
CACHE_HITS_TOTAL = Counter(
    "mcp_conductor_cache_hits_total",
    "Total read-cache hits in MCP Conductor",
    ["upstream"],
)
VALIDATION_ERRORS_TOTAL = Counter(
    "mcp_conductor_validation_errors_total",
    "Total pre-flight validation errors blocked before execution",
)


class SpanLogger:
    """Writes OTel-compatible span entries to JSONL."""

    def __init__(self, trace_file: Optional[Path] = None):
        self.trace_file = trace_file

    def record(
        self,
        name: str,
        start_ns: int,
        end_ns: int,
        attrs: Dict[str, Any],
    ) -> None:
        if not self.trace_file:
            return
        entry = {
            "span": name,
            "start_ms": round(start_ns / 1e6, 3),
            "duration_ms": round((end_ns - start_ns) / 1e6, 3),
            "attributes": attrs,
        }
        with self.trace_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

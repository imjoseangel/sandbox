import json
import time
from typing import Any, Dict, List, Optional


NOISE_EXACT_KEYS = frozenset(
    {
        "node_id",
        "gravatar_id",
        "site_admin",
        "user_view_type",
        "verification",
        "_links",
        "permissions",
        "reactions",
        "author_association",
        "tree",
    }
)


def _is_noise_key(key: str) -> bool:
    if key in NOISE_EXACT_KEYS:
        return True
    if key.endswith("_url") and key != "html_url":
        return True
    return False


def prune_empty(
    obj: Any, max_str_len: int = 600, strip_noise: bool = True
) -> Any:
    if isinstance(obj, str) and len(obj) > max_str_len:
        return obj[:max_str_len] + "..."
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if strip_noise and _is_noise_key(k):
                continue
            if v is None or v == "" or v == [] or v == {}:
                continue
            cleaned = prune_empty(v, max_str_len, strip_noise)
            if cleaned is not None and cleaned != "" and cleaned != [] and cleaned != {}:
                out[k] = cleaned
        return out
    if isinstance(obj, list):
        return [
            prune_empty(v, max_str_len, strip_noise)
            for v in obj
            if v is not None
        ]
    return obj


def project_keys(data: Any, pick: Optional[List[str]]) -> Any:
    if not pick or not isinstance(data, dict):
        return data
    return {k: data[k] for k in pick if k in data}


def compact_json(obj: Any, max_chars: int = 12000) -> str:
    text = json.dumps(
        prune_empty(obj), separators=(",", ":"), ensure_ascii=False
    )
    if len(text) > max_chars:
        return text[:max_chars] + "..."
    return text


class TTLCache:
    """Lightweight in-memory TTL cache for parallel-safe read tools."""

    def __init__(self) -> None:
        self._store: Dict[str, tuple[float, Any]] = {}

    @staticmethod
    def make_key(tool_key: str, args: Dict[str, Any]) -> str:
        return f"{tool_key}:{json.dumps(args, sort_keys=True)}"

    def get(self, key: str) -> tuple[bool, Any]:
        entry = self._store.get(key)
        if not entry:
            return False, None
        expires_at, val = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return False, None
        return True, val

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        self._store[key] = (time.monotonic() + ttl_seconds, value)

# Extending the Service

The service ships with a small, intentionally flat structure: a root MCP server composed of mounted sub-servers, a shared data client, and optional authentication and rate-limiting layers. The scaffolding around those — FastMCP, health probes, metrics, middleware — stays the same as functionality grows. This page walks through the common extension points.

The relevant layout:

```
app/
├── main.py              # FastMCP root server, mounts sub-servers
├── db.py                # RandomUserClient (default data source)
├── models.py            # Pydantic models for health/ready
├── core/
│   └── tools.py         # @mcp.tool()-decorated functions (public tools)
├── routers/
│   ├── k8s_health.py    # /healthz, /readyz
│   └── metrics.py       # Prometheus instrumentation
├── utils/
│   └── generator.py     # Shared helpers used by tools
└── auth/ middleware/    # Only present when use_authentication=y
```

---

## Adding a new tool

Tools are async functions decorated with `@mcp.tool(...)`. FastMCP 4 builds
the input and output JSON schemas from your type annotations, Pydantic
`Field` descriptions, and return types. Raise `ToolError` from
`fastmcp.exceptions` for client-facing errors (with `mask_error_details=True`,
unexpected exceptions are masked so internal details never leak).

Edit `app/core/tools.py`:

```python
from typing import Annotated

from fastmcp.exceptions import ToolError
from pydantic import Field


@mcp.tool(annotations={"readOnlyHint": True, "idempotentHint": True})
async def get_user_by_email(
    email: Annotated[
        str, Field(description="The email address to look up.")
    ],
) -> UserSearchResult:
    """Find a user by their email address.

    Does not modify server state.
    """
    if "@" not in email:
        raise ToolError("Invalid email address format.")
    client = RandomUserClient(quantity=1)
    records, total = client.fetch_users_by_email(email)
    return _build_search_result(records, total)
```

Because the `mcp` object is already mounted by `app/main.py`, the tool is discoverable as soon as the server reloads — no further registration needed.

---

## Mounting a new sub-server

When a new domain of tools grows large enough to warrant its own module, give it its own `FastMCP()` instance and mount it from the root.

**1. Define the sub-server** under `app/core/`:

```python
# app/core/policies.py
from fastmcp import FastMCP

mcp = FastMCP()


@mcp.tool()
async def lookup_policy(policy_id: str) -> str:
    """Retrieve a policy record by its identifier."""
    # ... fetch from the source of truth ...
    return f"Policy {policy_id}: ..."
```

**2. Mount it in `app/main.py`:**

```python
from app.core import policies

mcp.mount(policies.mcp)
```

The sub-server's tools are now advertised alongside the existing ones under the same root MCP transport.

---

## Swapping the data source

The default `RandomUserClient` in `app/db.py` reads a bundled JSON file. Most real extensions replace it with an HTTP client, a database adapter, or a shared internal SDK.

- **Keep the method contract.** `app/core/tools.py` calls `fetch_users_by_country`, `fetch_users_by_age`, etc. — changing those signatures forces tool-side changes too.
- **Instantiate lazily.** For expensive clients (DB connections, external auth), construct inside the tool rather than at module import so each worker gets its own resources.
- **Respect the tool return shape.** Tools return strings by default; if a tool needs to return structured data, FastMCP also accepts Pydantic models and dataclasses and serializes them to the client.

---

## Enabling authentication after generation

If the project was generated without authentication and you need it later, the boilerplate ships the required files under `_auth`-suffixed names. The pattern is what the post-gen hook's `authentication_implementation()` does:

1. Rename `app/main_auth.py` → `app/main.py`, `app/config_auth.py` → `app/config.py`, and keep `app/core/tools_auth.py` as a mount target for privileged tools.
2. Keep the `app/auth/` and `app/middleware/` directories (they're only removed when `use_authentication=n`).
3. Configure Entra ID in `app/config.py` (or via environment variables):
    - `AUTH_ENABLED` — set to `false` to deactivate auth when needed.
    - `AUTH_REQUIRE_TRANSPORT_TOKEN` — `false` by default so Marketplace/Gateway discovery and public tools remain accessible without a token, while tagged tools still enforce Bearer JWTs.
    - `AZURE_TENANT_ID` and `AZURE_AUDIENCE` — your tenant and expected JWT audience.
    - `GROUP_NAMES` — a `{group_id: human_name}` mapping used by `AuthorizationMiddleware`.
4. Tag privileged tools, resources, or prompts with `requires_group:<name>`, `requires_role:<role>`, or `requires_scope:<scope>` (for example in `app/core/tools_auth.py`).

See [Configuration](configuration.md) for the exact variables and their semantics.

---

## Writing custom middleware

`app/middleware/` is where MCP request-time concerns that don't belong inside
a tool live — logging, audit trails, auth (when enabled), per-request metrics.

FastMCP middleware subclasses `fastmcp.server.middleware.Middleware` (not
Starlette `BaseHTTPMiddleware`) and overrides hooks such as `on_message` or
`on_call_tool`:

```python
# app/middleware/logging.py
from fastmcp.server.middleware import Middleware, MiddlewareContext


class RequestLoggingMiddleware(Middleware):
    async def on_call_tool(self, context: MiddlewareContext, call_next):
        # ... pre-processing ...
        result = await call_next(context)
        # ... post-processing ...
        return result
```

Register it in `app/main.py`:

```python
mcp.add_middleware(RequestLoggingMiddleware())
```

---

## Adding Prometheus metrics

Custom metrics go through `app/routers/metrics.py`, which already registers default latency / request counters plus custom CPU/memory gauges.

To add a new metric:

```python
from prometheus_client import Counter

tool_invocations = Counter(
    name="tool_invocations_total",
    documentation="Total tool invocations by name",
    labelnames=["tool_name"],
)
```

Increment it wherever the measurement is natural — inside the tool, inside middleware, or from a callback. The `/metrics` endpoint picks up everything registered in the process registry.

---

## Testing your changes

The project includes pytest scaffolding under `tests/` using FastMCP's
in-memory `Client(mcp)` transport (`asyncio_mode = "auto"`). When adding a new
tool, sub-server, or middleware, aim to cover:

- The tool's happy path (typical inputs → structured `result.data`) and error
  cases (`pytest.raises(ToolError)` or `raise_on_error=False` + `is_error`).
- Public tool names, descriptions, annotations, and JSON `input_schema` via
  `await client.list_tools()` against the composed root `mcp` server.
- For auth changes, that unauthenticated callers are denied on protected tools
  and that group checks allow authorized callers.

Run the suite with `uv run pytest`. Linting, formatting, and type-checking are wired into `pre-commit`:

```bash
uv run ruff check --select I app tests
uv run ruff format --check app tests
uv run ruff check --fix app tests
uv run ty check app tests
uv run pytest
```

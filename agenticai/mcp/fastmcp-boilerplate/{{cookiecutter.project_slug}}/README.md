# {{cookiecutter.project_name}}

{{cookiecutter.project_description}}

This project was generated from the FastMCP boilerplate and provides a ready-to-use scaffold for building and deploying [Model Context Protocol](https://modelcontextprotocol.io) servers that expose tools to LLM clients.

---

## Features

- **FastMCP server**: Tool registration via `@mcp.tool()` decorators, schemas derived from type hints.
- **Composable sub-servers**: Split tools across modules and mount them from the root via `mcp.mount(...)`.
- **Health probes**: `GET /healthz` and `GET /readyz` for Kubernetes liveness/readiness.
- **Prometheus metrics**: `/metrics` with latency, request counts, request sizes, and custom CPU/memory gauges.
- **Optional authentication**: Entra ID JWT verification with per-component authorization (`requires_group`, `requires_role`, `requires_scope`), full catalog visibility, and `AUTH_ENABLED` toggle.
- **Containerization**: `Dockerfile` ready for deployment.
- **Quality Tooling**: `ruff` (linting/formatting), `ty` (type checking), `pytest`, `pre-commit`.

---

## Project Structure

```
{{cookiecutter.project_slug}}/
├── pyproject.toml              # Dependencies and tooling config
├── Dockerfile                  # Container definition
├── app/
│   ├── main.py                 # FastMCP root server + sub-server mounts
│   ├── db.py                   # Default data client (RandomUserClient)
│   ├── models.py               # Pydantic models (health/ready)
│   ├── core/
│   │   └── tools.py            # @mcp.tool() functions (public tools)
│   ├── routers/
│   │   ├── k8s_health.py       # /healthz, /readyz
│   │   └── metrics.py          # Prometheus instrumentation
│   ├── utils/
│   │   └── generator.py        # Shared helpers for tools
│   ├── auth/                   # JWT verifier + group middleware (auth variant)
│   └── middleware/             # Custom middleware (auth variant)
├── scripts/                    # Server startup and dev helpers
└── tests/                      # Test suite with default tools covered
```

---

## Prerequisites

- Python 3.13+
- [uv](https://github.com/astral-sh/uv) (recommended) or `pip`
- Docker (optional)

---

## Getting Started

1. **Install dependencies**:
    ```bash
    uv venv --python 3.13
    uv sync
    ```

2. **Start the server (production-style)**:
    ```bash
    bash scripts/start_prod_server.sh
    ```
    or equivalently:
    ```bash
    export PYTHONPATH=$PYTHONPATH:$PWD
    fastmcp run app/main.py --transport streamable-http --host 0.0.0.0 --port 8000
    ```
    You should see output similar to:
    ```
      ╭─────────────────────────────────────────────────────────────────────────────╮
      │                                                                             │
      │                         ▄▀▀ ▄▀█ █▀▀ ▀█▀ █▀▄▀█ █▀▀ █▀█                       │
      │                         █▀  █▀█ ▄▄█  █  █ ▀ █ █▄▄ █▀▀                       │
      │                                                                             │
      │                                FastMCP 2.14.1                               │
      │                                                                             │
      │                   🖥  Server name: Random User Generator                    │
      │                   📦 Transport:   HTTP                                      │
      │                   🔗 Server URL:  http://0.0.0.0:8000/mcp                   │
      │                                                                             │
      │                   📚 Docs:        https://gofastmcp.com                     │
      │                   🚀 Hosting:     https://fastmcp.cloud                     │
      │                                                                             │
      ╰─────────────────────────────────────────────────────────────────────────────╯

    [MM/DD/YY HH:MM:SS] INFO Starting MCP server with transport 'streamable-http' on http://0.0.0.0:8000/mcp
    INFO:     Started server process [40712]
    INFO:     Waiting for application startup.
    INFO:     Application startup complete.
    INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
    ```
    Once started, tools are reachable at `http://localhost:8000/mcp` — you can point any MCP client (Claude Desktop, Cursor, internal LLM app, or a tool like Postman) at that URL.

3. **Start the development server** (with MCP Inspector UI):
    ```bash
    bash scripts/start_dev_server.sh
    ```
    Output:
    ```
    Starting MCP inspector...
    ⚙️  Proxy server listening on localhost:6277
    🔑 Session token: xxxxxxxxxxxxxxxxxxxxxxxx
       Use this token to authenticate requests or set DANGEROUSLY_OMIT_AUTH=true to disable auth

    🚀 MCP Inspector is up and running at:
       http://localhost:6274/?MCP_PROXY_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxx

    🌐 Opening browser...
    ```
    A browser window opens with the **MCP Inspector** UI, where every registered tool is listed with its schema and can be invoked interactively without an LLM in the loop.

---

## Endpoints

| Surface | Endpoint | Purpose |
|---------|----------|---------|
| MCP | `/mcp` | MCP streamable-http transport — tool discovery and invocation. |
| Health | `GET /healthz` | Liveness probe. |
| Health | `GET /readyz` | Readiness probe. |
| Metrics | `GET /metrics` | Prometheus metrics (latency, requests, CPU/memory). |

---

## Tool Development

Tools are async Python functions decorated with `@mcp.tool()`. FastMCP reads each function's type hints and docstring to derive its schema automatically.

```python
from fastmcp import FastMCP

mcp = FastMCP()


@mcp.tool()
async def greet(name: str) -> str:
    """Return a friendly greeting."""
    return f"Hello, {name}!"
```

Mount the sub-server in `app/main.py` via `mcp.mount(...)` and the tool is discoverable by any connected MCP client.

The default server ships with three tools over a local JSON dataset:

- `get_users_from(country_code, quantity)`
- `get_users_older_than(age, quantity)`
- `get_users_with_gender(gender, quantity)`

Replace them, extend them, or add new ones — see the **Extending the Service** page in the TechDocs.

---

## Optional Features

### Authentication

When the project was generated with `use_authentication=y`, `AuthorizationMiddleware` verifies Entra ID Bearer JWTs via `JWTVerifier` and enforces `requires_group`, `requires_role`, and `requires_scope` tags on execution while keeping all tools visible for Marketplace/Gateway discovery. Set `AUTH_ENABLED=false` to deactivate auth when needed.

Privileged tools live in `app/core/tools_auth.py` and are mounted only in the auth-aware main entrypoint.

Authentication files are omitted when generated with `use_authentication=n`.

---

## Development and Testing

We use `pre-commit` and `ruff` to ensure code quality.

### Quality Checks

```bash
# Import sorting
uv run ruff check --select I app tests

# Formatting
uv run ruff format --check app tests

# Fix linting issues automatically
uv run ruff check --fix app tests

# Type checking
uv run ty check app tests
```

### Running Tests

```bash
uv run pytest
```

### Pre-commit Hooks

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

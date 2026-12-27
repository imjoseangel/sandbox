# MCP Server

Welcome to the technical documentation for this service.

This project is a **Model Context Protocol (MCP) server** built on [FastMCP](https://gofastmcp.com). It exposes a set of tools — Python functions callable by any MCP-compliant client (Claude Desktop, Cursor, internal LLM applications) — over the `streamable-http` transport, with Kubernetes-ready health probes and Prometheus metrics baked in.

The codebase was generated from the FastMCP boilerplate and includes everything needed to ship a production-ready tool-serving microservice: typed Python tools, optional authentication via Entra ID JWTs with per-component access control, and built-in observability.

## What this service provides

- **Tool discovery and invocation** — MCP clients connect to `/mcp` and discover every function decorated with `@mcp.tool()`, then invoke them with structured arguments.
- **Mounted sub-servers** — tools, health probes, and any additional domains are composed into the root server via `mcp.mount(...)`.
- **Health probes** — `GET /healthz` and `GET /readyz` for Kubernetes liveness/readiness gating.
- **Prometheus metrics** — `GET /metrics` exposes latency, request counts, sizes, and custom CPU/memory gauges.
- **Optional authentication** — when generated with `use_authentication=y`, the server verifies Entra ID JWTs and enforces per-component access on tagged tools, resources, and prompts via `AuthorizationMiddleware`.

## Where to go next

| Page | What it covers |
|------|----------------|
| [Overview](overview.md) | Features, project layout, prerequisites, local setup, production and development server commands. |
| [Use Case](UseCase.md) | What this service is used for in practice — representative scenarios showing how tools are exposed, tested, and protected. |
| [Extending the Service](extending.md) | How to add new tools, mount new sub-servers, swap data sources, and customize auth or middleware. |
| [Configuration](configuration.md) | Environment variables for authentication, horizontal scaling, and server startup. |

## Quick reference

Once the server is running, the most important surfaces are:

| Surface | Endpoint | Purpose |
|---------|----------|---------|
| MCP | `/mcp` | MCP streamable-http transport (tool discovery + invocation). |
| Health | `GET /healthz` | Liveness probe. |
| Health | `GET /readyz` | Readiness probe. |
| Metrics | `GET /metrics` | Prometheus metrics. |

Start the server with:

```bash
export PYTHONPATH=$PYTHONPATH:$PWD
fastmcp run app/main.py --transport streamable-http --host 0.0.0.0 --port 8000
```

Or use the bundled script:

```bash
bash scripts/start_prod_server.sh
```

For an interactive UI during development (MCP Inspector), use `scripts/start_dev_server.sh` — see the [Use Case](UseCase.md) page for details.

## Component metadata

The DevHub catalogue entry for this service is driven by `catalog-info.yaml` at the repository root. It carries the component's name, owner, lifecycle, tags, and the TechDocs reference that generates this site.

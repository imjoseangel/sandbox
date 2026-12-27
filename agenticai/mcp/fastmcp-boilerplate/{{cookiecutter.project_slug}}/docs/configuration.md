# Configuration

Runtime configuration lives in `app/config.py` (present only when the project was generated with `use_authentication=y`) and in the command-line flags passed to `fastmcp run`. This page documents each setting, grouped by the subsystem it controls.

---

## Authentication & authorization (optional — `use_authentication=y`)

When authentication is enabled, the server verifies Entra ID (Azure AD) JWTs
with `JWTVerifier` (JWKS + issuer + optional audience) and enforces
per-component authorization at execution time via `AuthorizationMiddleware`.

All tools, resources, and prompts remain visible in `list_tools` /
`list_resources` / `list_prompts` so internal marketplaces and gateways can
always discover the full catalog, even when a caller lacks permission to
execute protected items.

| Variable | Required | Default | Description |
|----------|:---:|:---:|-------------|
| `AUTH_ENABLED` |   | `true` | Master switch to enable or deactivate authentication and authorization (e.g. set `AUTH_ENABLED=false` for local development or troubleshooting). |
| `AUTH_REQUIRE_TRANSPORT_TOKEN` |   | `false` | When `false`, unauthenticated callers (such as an Internal Marketplace or Gateway) can call `initialize`, `list_tools`, and public tools while protected items still require a valid Bearer JWT. Set to `true` to require a valid Bearer JWT on every `/mcp` HTTP request. |
| `AZURE_TENANT_ID` | ✅ | `00000000-0000-0000-0000-000000000000` | Entra ID (Azure AD) tenant ID used to build the JWKS URI and issuer URL. Override with your tenant ID. |
| `AZURE_AUDIENCE` |   | `None` | Expected JWT `aud` claim (recommended in production — set to your Entra app ID URI or client ID so tokens issued for other apps in the same tenant are rejected). |
| `GROUP_NAMES` |   | `{"11111111-...": "Writers"}` | Mapping of Entra ID group IDs to human-readable names used by `requires_group:<name>` tags. |

Tag any tool, resource, or prompt to protect it individually:

- `tags={"requires_group:Writers"}` — requires Entra group ID or mapped name in `claims["groups"]`
- `tags={"requires_role:Admin"}` — requires Entra app role in `claims["roles"]`
- `tags={"requires_scope:write"}` — requires OAuth scope in `token.scopes`

Multiple tags combine with AND logic. Missing or invalid/expired tokens on
protected components are explicitly rejected rather than downgraded to
anonymous access.

These files and variables are absent entirely when the project was generated
with `use_authentication=n`.

---

## Server startup & horizontal scaling

The server is exposed as a FastMCP ASGI application (`app = mcp.http_app(stateless_http=...)`) served by Uvicorn.

| Variable | Required | Default | Description |
|----------|:---:|:---:|-------------|
| `PYTHONPATH` | ✅ (when running from repo root) | — | Must include the project root so `import app.*` resolves correctly. |
| `FASTMCP_STATELESS_HTTP` |   | `true` | Enables stateless Streamable HTTP mode so requests can be routed to any pod or Uvicorn worker without session affinity. Set to `false` only for single-instance deployments that require in-memory sessions. |
| `WEB_CONCURRENCY` |   | `1` (Docker) / `4` (`start_prod_server.sh`) | Number of Uvicorn worker processes. Requires `FASTMCP_STATELESS_HTTP=true` when `> 1`. |

### Why stateless HTTP mode is enabled by default

By default, FastMCP stores Streamable HTTP sessions in memory on each server instance. Behind a load balancer (Kubernetes Service/Ingress, nginx, Traefik, HAProxy) or across multiple Uvicorn workers, follow-up requests routed to a different instance fail — and sticky sessions do not work reliably because many MCP clients do not forward `Set-Cookie` headers.

With `FASTMCP_STATELESS_HTTP=true`, each request creates a fresh transport context so replicas scale horizontally without session affinity.

Start the production server with multiple workers:

```bash
FASTMCP_STATELESS_HTTP=true uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

Or use the bundled script:

```bash
bash scripts/start_prod_server.sh
```

For an interactive MCP Inspector session (development only):

```bash
bash scripts/start_dev_server.sh
```

### Reverse proxy & distributed state notes

- **Reverse proxy / Ingress SSE settings**: Disable response buffering (`proxy_buffering off`), use HTTP/1.1 keep-alive, and raise read/send timeouts (e.g. `300s`) so streaming responses are delivered immediately.
- **Rate limiting**: Enforce global rate limits at your Ingress or API Gateway rather than in-memory per worker process.
- **Resumable SSE / OAuth Proxy**: If you later add SSE polling (`EventStore`) or an OAuth Proxy across replicas, back them with a shared `RedisStore` (and `FernetEncryptionWrapper` + explicit `jwt_signing_key` for OAuth Proxy). See [FastMCP HTTP Deployment](https://gofastmcp.com/docs/deployment/http.md#horizontal-scaling).

---

## MCP transport

FastMCP supports several transports. This boilerplate defaults to `streamable-http`, which is the most broadly compatible for remote MCP clients.

| Transport | Notes |
|-----------|-------|
| `streamable-http` (default) | HTTP with streaming support. Recommended for production. |
| `sse` | Server-Sent Events — supported by some clients as a fallback. |
| `stdio` | Local-only transport used by clients that spawn the server as a subprocess (e.g. Claude Desktop). |

Switch transport by passing `--transport <name>` to the `fastmcp run` command. The `/healthz`, `/readyz`, and `/metrics` routes continue to work over HTTP-based transports.

---

## Configuration tips

- **Placeholders fail loudly.** The default Azure tenant and group IDs in `app/config.py` are placeholders; misconfiguration surfaces as rejected tokens rather than silent degradation.
- **Secrets handling.** Never commit real tenant IDs, group IDs, or client secrets to a public repo. Use your platform's secret manager (Vault, Azure Key Vault, AWS Secrets Manager, etc.) to inject values at deploy time.
- **Port selection.** The server runs on `8000` by default. Any ingress or service URL must match this unless the port is overridden via the `fastmcp run` flags.
- **Prometheus exposure.** `/metrics` is unauthenticated by design — scope access at the network or ingress layer if the metrics contain sensitive labels.

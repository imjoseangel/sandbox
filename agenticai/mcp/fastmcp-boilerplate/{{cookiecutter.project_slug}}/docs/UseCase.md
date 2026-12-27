# Use Cases

This service exposes a set of tools to any MCP-compliant client. The scenarios below describe the shapes of work it is designed to handle, so they stay applicable whether the tools stay as the default random-user helpers or evolve into a domain-specific toolbox (document retrieval, ticket lookups, financial checks, etc.).

---

## 1. Tool-serving for LLM clients

**Scenario.** An MCP client — Claude Desktop, Cursor, an internal LLM application — needs to discover and invoke a stable set of tools as part of a conversation.

**How the service handles it.**

* The client connects to the server's `/mcp` endpoint over `streamable-http`.
* FastMCP advertises every function decorated with `@mcp.tool()` along with its typed arguments and docstring.
* The client selects a tool (based on the LLM's reasoning), sends a tool-call message, and receives the return value back through the same transport.
* Errors surface as MCP error responses, so the client can react or retry without parsing provider-specific strings.

Because tool registration happens via decorators, adding new capabilities is a matter of writing a Python function — no protocol-level wiring is required.

---

## 2. Interactive tool development via MCP Inspector

**Scenario.** A developer needs to iterate on a new tool, inspect its schema, and invoke it with sample arguments before wiring any LLM client to it.

**How the service handles it.**

* Run `bash scripts/start_dev_server.sh` to launch the server alongside the **MCP Inspector** web UI.
* The Inspector renders each registered tool's name, description, and argument schema derived from the function's type hints.
* Invocations are dispatched through a proxy and results render inline — no LLM needed in the loop.
* Pair this with your normal editor/test cycle to validate behavior before integration.

This is the fastest feedback loop when building or modifying tools.

---

## 3. Scoped tool access via authentication and groups

**Scenario.** Some tools need to be callable only by specific consumers — an internal audit tool, a write-path to a shared dataset, or anything with a compliance boundary.

**How the service handles it.**

* When the project is generated with `use_authentication=y`, incoming MCP requests carry Azure AD JWTs verified by `JWTAuthenticator`.
* `GroupAuthMiddleware` extracts the caller's Azure AD group claims and checks them against the configured `GROUP_NAMES` mapping (`app/config.py`).
* Tools that require a specific group are grouped under `app/core/tools_auth.py` and mounted only in the authenticated variant — unauthenticated callers fall back to an anonymous identity with no group access.
* The result: a public tool surface and a privileged one in the same server, without any per-tool boilerplate beyond grouping.

Useful when the same server needs to expose both general-purpose and restricted capabilities.

---

## Extending these patterns

The scenarios above describe *how* this service delivers tool capabilities; *what* the tools actually do is defined under `app/core/`. Swapping the default random-user tools for document lookups, API shims, or any domain-specific pipeline does not require changes to the MCP transport, health probes, metrics, or auth layer — those are provided by the boilerplate and remain in place as the tool surface evolves.

# AI-Assisted Development Guide

This project is built on **FastMCP 4** (`fastmcp>=4.2.0,<5.0.0`). Follow
these instructions before writing or modifying server code.

## 1. Version-Matched Documentation

- Start from the FastMCP documentation index: `https://gofastmcp.com/llms.txt`
- Unversioned pages describe **FastMCP 4** (do not use `/v2/` or `/v3/`
  pages).
- Fetch only the pages relevant to your task using their `.md` URLs (for
  example `https://gofastmcp.com/docs/servers/tools.md`). Avoid loading
  `llms-full.txt`.
- Check the installed version before writing code:
  ```bash
  uv run python -c "import fastmcp; print(fastmcp.__version__)"
  ```
- When docs and installed signatures disagree, trust the installed package.

## 2. FastMCP Server Authoring Skill

If your coding agent supports skills, install and use the official
`fastmcp-server` skill:

```bash
npx skills add https://gofastmcp.com --skill fastmcp-server
```

## 3. Server Design Rules

- **Typed Schemas**: Use `Annotated[..., Field(description=...)]`, `Literal`,
  or `StrEnum` for closed choices. Set `annotations` (`readOnlyHint`,
  `destructiveHint`, `idempotentHint`, `openWorldHint`) on every tool.
- **Bounded Results**: Return structured Pydantic models that report `count`,
  `total_matches`, and `has_more` when results are bounded.
- **Explicit Errors**: Raise `ToolError`, `ResourceError`, or `PromptError`
  from `fastmcp.exceptions` for client-facing errors. Keep
  `mask_error_details=True` on `FastMCP(...)` so backend internals never leak.
- **Middleware**: Subclass `fastmcp.server.middleware.Middleware` (not
  Starlette `BaseHTTPMiddleware`) when registering via `mcp.add_middleware`.

## 4. Verification

Never assume an import or edit works without verifying through a real
`fastmcp.Client(mcp)` connection:

```bash
uv run ruff check app tests
uv run ruff format --check app tests
uv run ty check app tests
uv run pytest
```

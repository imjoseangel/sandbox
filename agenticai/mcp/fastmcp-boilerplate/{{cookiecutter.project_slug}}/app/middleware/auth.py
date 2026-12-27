from fastmcp.exceptions import PromptError, ResourceError, ToolError
from fastmcp.server.auth import AccessToken
from fastmcp.server.auth.providers.jwt import JWTVerifier
from fastmcp.server.dependencies import get_access_token, get_http_headers
from fastmcp.server.middleware import Middleware, MiddlewareContext

from app.config import settings

_AUTH_TAG_PREFIXES = ("requires_group:", "requires_role:", "requires_scope:")


class AuthorizationMiddleware(Middleware):
    """Execution-time authorization middleware for tools, resources, and prompts.

    Intentionally does NOT filter list_tools / list_resources / list_prompts
    so internal marketplaces and gateways can always discover the full catalog,
    while enforcing JWT verification and group/role/scope checks on execution.
    Set AUTH_ENABLED=false to deactivate authentication and authorization.
    """

    def __init__(self, verifier: JWTVerifier) -> None:
        self.verifier = verifier

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        if settings.AUTH_ENABLED and context.fastmcp_context:
            tool = await context.fastmcp_context.fastmcp.get_tool(
                context.message.name
            )
            if tool is not None:
                await self._authorize_tags(tool.tags, ToolError)

        return await call_next(context)

    async def on_read_resource(self, context: MiddlewareContext, call_next):
        if settings.AUTH_ENABLED and context.fastmcp_context:
            resource = await context.fastmcp_context.fastmcp.get_resource(
                str(context.message.uri)
            )
            if resource is not None:
                await self._authorize_tags(resource.tags, ResourceError)

        return await call_next(context)

    async def on_get_prompt(self, context: MiddlewareContext, call_next):
        if settings.AUTH_ENABLED and context.fastmcp_context:
            prompt = await context.fastmcp_context.fastmcp.get_prompt(
                context.message.name
            )
            if prompt is not None:
                await self._authorize_tags(prompt.tags, PromptError)

        return await call_next(context)

    async def _authorize_tags(
        self,
        tags: set[str],
        error_cls: type[ToolError | ResourceError | PromptError],
    ) -> None:
        auth_tags = [tag for tag in tags if tag.startswith(_AUTH_TAG_PREFIXES)]
        if not auth_tags:
            return

        token = await self._resolve_access_token(error_cls)

        for tag in auth_tags:
            kind, required = tag.split(":", 1)
            if kind == "requires_group" and not self._has_group(
                token, required
            ):
                raise error_cls(f"Access denied: requires group '{required}'.")
            if kind == "requires_role" and not self._has_role(token, required):
                raise error_cls(f"Access denied: requires role '{required}'.")
            if kind == "requires_scope" and required not in token.scopes:
                raise error_cls(f"Access denied: requires scope '{required}'.")

    async def _resolve_access_token(
        self, error_cls: type[ToolError | ResourceError | PromptError]
    ) -> AccessToken:
        token = get_access_token()
        if token is not None:
            return token

        headers = get_http_headers() or {}
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            raise error_cls("Authentication required: missing Bearer token.")

        raw_token = auth_header.split(" ", 1)[1].strip()
        if not raw_token:
            raise error_cls("Authentication required: missing Bearer token.")

        verified = await self.verifier.verify_token(raw_token)
        if verified is None:
            raise error_cls("Authentication failed: invalid or expired token.")
        return verified

    @staticmethod
    def _has_group(token: AccessToken, required_group: str) -> bool:
        token_group_ids = set(token.claims.get("groups", []))
        effective_groups = token_group_ids.copy()
        for gid in token_group_ids:
            if name := settings.GROUP_NAMES.get(gid):
                effective_groups.add(name)
        return required_group in effective_groups

    @staticmethod
    def _has_role(token: AccessToken, required_role: str) -> bool:
        return required_role in set(token.claims.get("roles", []))

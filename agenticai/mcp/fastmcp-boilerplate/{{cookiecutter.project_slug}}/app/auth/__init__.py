import httpx2
from fastmcp.server.auth.providers.jwt import JWTVerifier

from app.config import settings

jwks_http_client = httpx2.AsyncClient(
    timeout=10,
    limits=httpx2.Limits(max_connections=20, max_keepalive_connections=10),
)


def build_jwt_verifier() -> JWTVerifier:
    """Create the Entra ID JWTVerifier with pooled JWKS HTTP client."""
    return JWTVerifier(
        jwks_uri=(
            f"https://login.microsoftonline.com/"
            f"{settings.AZURE_TENANT_ID}/discovery/v2.0/keys"
        ),
        issuer=(
            f"https://login.microsoftonline.com/"
            f"{settings.AZURE_TENANT_ID}/v2.0"
        ),
        audience=settings.AZURE_AUDIENCE,
        http_client=jwks_http_client,
    )


verifier = build_jwt_verifier()

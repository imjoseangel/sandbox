from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Set AUTH_ENABLED=false to deactivate authentication & authorization
    AUTH_ENABLED: bool = True
    # When True, require a valid Bearer JWT on all /mcp HTTP requests;
    # when False, allow unauthenticated discovery (e.g. Marketplace/Gateway)
    # and public tools while still enforcing JWT + claims on protected items.
    AUTH_REQUIRE_TRANSPORT_TOKEN: bool = False

    AZURE_TENANT_ID: str = "00000000-0000-0000-0000-000000000000"
    AZURE_AUDIENCE: str | None = None
    GROUP_NAMES: dict[str, str] = {
        "11111111-1111-1111-1111-111111111111": "Writers"
    }


settings = Settings()

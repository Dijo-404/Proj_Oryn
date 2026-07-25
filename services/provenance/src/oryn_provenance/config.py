from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://oryn:oryn@postgres/oryn"
    signing_key_id: str = "oryn-demo-2026-01"
    ed25519_private_key: str | None = None
    draft_bucket: str = "oryn-drafts-dev"
    verify_freshness_seconds: int = 0

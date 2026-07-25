from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql://oryn:oryn@postgres/oryn"
    b2_event_signing_secret: str = ""
    published_bucket: str = "oryn-published-dev"
    edge_base_url: str = "http://edge:8080"
    slack_webhook_url: str | None = None

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = Field(
        "postgresql://oryn:oryn@postgres/oryn", alias="DATABASE_URL"
    )
    b2_event_signing_secret: str = Field("", alias="B2_EVENT_SIGNING_SECRET")
    b2_key_id: str = Field("", alias="B2_KEY_ID")
    b2_app_key: str = Field("", alias="B2_APP_KEY")
    b2_region: str = Field("us-west-004", alias="B2_REGION")
    b2_endpoint_url: str = Field("", alias="B2_ENDPOINT_URL")
    b2_draft_bucket: str = Field("oryn-drafts-dev", alias="B2_DRAFT_BUCKET")
    published_bucket: str = Field("oryn-published-dev", alias="B2_PUBLISHED_BUCKET")
    edge_base_url: str = Field("http://edge:8080", alias="EDGE_BASE_URL")
    slack_webhook_url: str | None = Field(None, alias="SLACK_WEBHOOK_URL")

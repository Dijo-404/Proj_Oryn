"""Environment configuration scoped to Edge permissions."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EdgeSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = Field(
        default="postgresql+asyncpg://oryn_edge:oryn_edge@postgres:5432/oryn",
        validation_alias="EDGE_DATABASE_URL",
    )
    rabbitmq_url: str = Field(
        default="amqp://guest:guest@rabbitmq:5672/",
        validation_alias="ORYN_RABBITMQ_URL",
    )
    workflow_base_url: str = Field(
        default="http://workflow:8081", validation_alias="ORYN_WORKFLOW_BASE_URL"
    )
    environment: str = Field(default="development", validation_alias="ORYN_ENV")
    log_level: str = Field(default="INFO", validation_alias="ORYN_LOG_LEVEL")
    github_webhook_secret: str = Field(
        default="development-webhook-secret",
        validation_alias="GITHUB_WEBHOOK_SECRET",
    )
    github_app_id: str = Field(default="", validation_alias="GITHUB_APP_ID")
    github_app_private_key: str = Field(default="", validation_alias="GITHUB_APP_PRIVATE_KEY")
    github_oauth_client_id: str = Field(default="", validation_alias="GITHUB_OAUTH_CLIENT_ID")
    github_oauth_client_secret: str = Field(
        default="", validation_alias="GITHUB_OAUTH_CLIENT_SECRET"
    )
    github_oauth_redirect_uri: str = Field(
        default="http://localhost:8080/auth/github/callback",
        validation_alias="GITHUB_OAUTH_REDIRECT_URI",
    )
    session_secret: str = Field(
        default="development-session-secret-change-me",
        min_length=32,
        validation_alias="ORYN_SESSION_SECRET",
    )
    reviewer_allowlist: str = Field(
        default="demo-reviewer", validation_alias="ORYN_REVIEWER_ALLOWLIST"
    )
    allowed_release_actions: str = Field(
        default="published", validation_alias="ORYN_GITHUB_RELEASE_ACTIONS"
    )
    b2_draft_bucket: str = Field(default="oryn-drafts-dev", validation_alias="B2_DRAFT_BUCKET")
    snapshot_root: Path = Field(
        default=Path("/tmp/oryn-edge-snapshots"),
        validation_alias="ORYN_SNAPSHOT_ROOT",
    )
    max_webhook_bytes: int = Field(
        default=2_000_000, gt=0, validation_alias="ORYN_MAX_WEBHOOK_BYTES"
    )
    session_ttl_seconds: int = Field(default=28_800, gt=0)
    oauth_state_ttl_seconds: int = Field(default=600, gt=0)
    cookie_secure: bool = Field(default=True, validation_alias="ORYN_COOKIE_SECURE")

    @property
    def reviewers(self) -> frozenset[str]:
        return frozenset(
            item.strip().lower() for item in self.reviewer_allowlist.split(",") if item
        )

    @property
    def release_actions(self) -> frozenset[str]:
        return frozenset(item.strip() for item in self.allowed_release_actions.split(",") if item)

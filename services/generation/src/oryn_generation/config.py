"""
Generation Service configuration.

All settings are read from environment variables.
Secrets (API keys, B2 keys) must never appear in event payloads or logs.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Database ---
    generation_database_url: str = Field(
        ...,
        alias="GENERATION_DATABASE_URL",
        description="PostgreSQL async DSN for the oryn_generation schema.",
    )

    # --- RabbitMQ ---
    oryn_rabbitmq_url: str = Field(
        ...,
        alias="ORYN_RABBITMQ_URL",
        description="amqp(s):// DSN for RabbitMQ.",
    )

    # --- B2 / S3-compatible draft storage ---
    b2_key_id: str = Field("", alias="B2_KEY_ID")
    b2_app_key: str = Field("", alias="B2_APP_KEY")
    b2_region: str = Field("us-west-004", alias="B2_REGION")
    b2_draft_bucket: str = Field("oryn-drafts-dev", alias="B2_DRAFT_BUCKET")
    b2_endpoint_url: str = Field("", alias="B2_ENDPOINT_URL")  # optional override for tests

    # --- Provider policy ---
    oryn_provider_policy_path: Path = Field(
        Path("config/providers.fake.yaml"),
        alias="ORYN_PROVIDER_POLICY_PATH",
    )

    # --- Development cache ---
    oryn_generation_cache_enabled: bool = Field(True, alias="ORYN_GENERATION_CACHE_ENABLED")
    oryn_generation_cache_bypass: bool = Field(False, alias="ORYN_GENERATION_CACHE_BYPASS")

    # --- Storage limits ---
    oryn_max_draft_bytes: int = Field(
        500 * 1024 * 1024,  # 500 MB
        alias="ORYN_MAX_DRAFT_BYTES",
    )

    # --- Provider API keys (never logged or emitted) ---
    gmicloud_api_key: str = Field("", alias="GMICLOUD_API_KEY")
    elevenlabs_api_key: str = Field("", alias="ELEVENLABS_API_KEY")
    lmnt_api_key: str = Field("", alias="LMNT_API_KEY")
    stability_api_key: str = Field("", alias="STABILITY_API_KEY")
    runway_api_key: str = Field("", alias="RUNWAY_API_KEY")
    luma_api_key: str = Field("", alias="LUMA_API_KEY")

    # --- Service identity ---
    oryn_env: str = Field("production", alias="ORYN_ENV")
    log_level: str = Field("INFO", alias="LOG_LEVEL")

    # --- Storage backend ---
    oryn_storage_backend: str = Field(
        "b2",
        alias="ORYN_STORAGE_BACKEND",
        description="'b2' for production, 'filesystem' for tests.",
    )
    oryn_storage_fs_root: Path = Field(
        Path("/tmp/oryn-storage"),
        alias="ORYN_STORAGE_FS_ROOT",
    )

    @field_validator("oryn_provider_policy_path", mode="before")
    @classmethod
    def _resolve_policy_path(cls, v: str | Path) -> Path:
        return Path(v)


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings

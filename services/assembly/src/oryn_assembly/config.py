"""Assembly Service configuration."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    assembly_database_url: str = Field(..., alias="ASSEMBLY_DATABASE_URL")
    oryn_rabbitmq_url: str = Field(..., alias="ORYN_RABBITMQ_URL")

    # B2 storage
    b2_key_id: str = Field("", alias="B2_KEY_ID")
    b2_app_key: str = Field("", alias="B2_APP_KEY")
    b2_region: str = Field("us-west-004", alias="B2_REGION")
    b2_draft_bucket: str = Field("oryn-drafts-dev", alias="B2_DRAFT_BUCKET")
    b2_endpoint_url: str = Field("", alias="B2_ENDPOINT_URL")

    # Assembly workspace
    oryn_assembly_tmp_root: Path = Field(Path("/tmp/oryn"), alias="ORYN_ASSEMBLY_TMP_ROOT")
    oryn_max_draft_bytes: int = Field(500 * 1024 * 1024, alias="ORYN_MAX_DRAFT_BYTES")
    oryn_assembly_max_files: int = Field(10, alias="ORYN_ASSEMBLY_MAX_FILES")

    # Storage backend
    oryn_storage_backend: str = Field("b2", alias="ORYN_STORAGE_BACKEND")
    oryn_storage_fs_root: Path = Field(Path("/tmp/oryn-storage"), alias="ORYN_STORAGE_FS_ROOT")

    # Environment
    oryn_env: str = Field("production", alias="ORYN_ENV")
    log_level: str = Field("INFO", alias="LOG_LEVEL")

    # FFmpeg binary paths (default: system PATH)
    ffmpeg_bin: str = Field("ffmpeg", alias="FFMPEG_BIN")
    ffprobe_bin: str = Field("ffprobe", alias="FFPROBE_BIN")


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings

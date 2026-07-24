"""Environment-only Workflow configuration."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkflowSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = Field(
        default="postgresql+asyncpg://oryn_workflow:oryn_workflow@postgres:5432/oryn",
        validation_alias="WORKFLOW_DATABASE_URL",
    )
    rabbitmq_url: str = Field(
        default="amqp://guest:guest@rabbitmq:5672/",
        validation_alias="ORYN_RABBITMQ_URL",
    )
    environment: str = Field(default="development", validation_alias="ORYN_ENV")
    log_level: str = Field(default="INFO", validation_alias="ORYN_LOG_LEVEL")
    policy_version: str = Field(default="demo-v1", validation_alias="ORYN_POLICY_VERSION")
    max_cost_microusd: int = Field(default=500_000, ge=0, validation_alias="ORYN_MAX_COST_MICROUSD")
    max_runtime_seconds: int = Field(default=900, gt=0, validation_alias="ORYN_MAX_RUNTIME_SECONDS")
    script_estimated_cost_microusd: int = Field(default=20_000, ge=0)
    image_estimated_cost_microusd: int = Field(default=120_000, ge=0)
    voice_estimated_cost_microusd: int = Field(default=60_000, ge=0)
    score_estimated_cost_microusd: int = Field(default=30_000, ge=0)
    score_enabled: bool = True
    video_enabled: bool = False
    source_commit: str = Field(default="0000000000000000000000000000000000000000")

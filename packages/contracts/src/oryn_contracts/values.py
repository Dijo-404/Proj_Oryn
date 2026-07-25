"""Shared Oryn value objects."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .types import B2Uri, CrossServiceId, MoneyMicrousd, Sha256, UtcDatetime


class StrictModel(BaseModel):
    """Base model used by every wire contract."""

    model_config = ConfigDict(extra="forbid", strict=True)


ArtifactKind = Literal[
    "source_snapshot",
    "storyboard",
    "hero_image",
    "narration_audio",
    "background_score",
    "generated_video",
    "release_video",
    "audio_changelog",
    "genblaze_manifest",
    "manifest_candidate",
    "signed_manifest",
    "detached_signature",
    "public_key",
    "publication_marker",
]


class ArtifactRef(StrictModel):
    artifact_id: CrossServiceId
    kind: ArtifactKind
    uri: B2Uri
    sha256: Sha256
    media_type: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(ge=0)
    duration_ms: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def dimensions_are_paired(self) -> "ArtifactRef":
        if (self.width is None) != (self.height is None):
            raise ValueError("artifact width and height must be supplied together")
        return self


class ProviderAttempt(StrictModel):
    sequence: int = Field(ge=1)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    status: Literal["started", "succeeded", "failed", "unknown"]
    latency_ms: int = Field(ge=0)
    estimated_cost_microusd: MoneyMicrousd
    actual_cost_microusd: MoneyMicrousd
    error_class: str | None = None
    fallback_from: str | None = None
    external_job_id_hash: Sha256 | None = None


FailureCode = Literal[
    "INVALID_MESSAGE",
    "INVALID_SOURCE",
    "INVALID_STATE",
    "UNSUPPORTED_INPUT",
    "CLAIM_GROUNDING_FAILED",
    "PROVIDER_AUTH_FAILED",
    "PROVIDER_RATE_LIMITED",
    "PROVIDER_TIMEOUT",
    "PROVIDER_POLICY_REJECTED",
    "PROVIDER_EXHAUSTED",
    "BUDGET_EXCEEDED",
    "DEADLINE_EXCEEDED",
    "ARTIFACT_NOT_FOUND",
    "ARTIFACT_HASH_MISMATCH",
    "MEDIA_VALIDATION_FAILED",
    "SIGNATURE_FAILED",
    "UNKNOWN_SIGNING_KEY",
    "PUBLICATION_FAILED",
    "RETENTION_CHECK_FAILED",
    "NOTIFICATION_FAILED",
    "INTERNAL_ERROR",
]


class FailureData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    stage: str = Field(min_length=1)
    code: FailureCode
    retryable: bool
    attempt: int = Field(ge=1)
    provider: str | None = None
    safe_message: str = Field(min_length=1, max_length=1000)
    occurred_at: UtcDatetime

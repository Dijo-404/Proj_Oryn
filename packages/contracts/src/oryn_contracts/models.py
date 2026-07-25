"""
Pydantic v2 models for all Oryn shared contracts.

Source of truth: plan/shared-contracts.md
All schemas use additionalProperties: false (model_config forbid extra).
Timestamps are RFC 3339 UTC strings. SHA-256 is 64-char lowercase hex.
Currency is integer micro-USD. IDs are UUIDv7/ULID nonempty strings.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_B2_URI_RE = re.compile(r"^b2://[^/]+/.+$")


def _strict() -> ConfigDict:
    return ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------------------
# Shared enumerations
# ---------------------------------------------------------------------------


class ArtifactKind(str, Enum):
    source_snapshot = "source_snapshot"
    storyboard = "storyboard"
    hero_image = "hero_image"
    narration_audio = "narration_audio"
    background_score = "background_score"
    generated_video = "generated_video"
    release_video = "release_video"
    audio_changelog = "audio_changelog"
    genblaze_manifest = "genblaze_manifest"
    manifest_candidate = "manifest_candidate"
    signed_manifest = "signed_manifest"
    detached_signature = "detached_signature"
    public_key = "public_key"
    publication_marker = "publication_marker"


class ProviderAttemptStatus(str, Enum):
    started = "started"
    succeeded = "succeeded"
    failed = "failed"
    unknown = "unknown"


class FailureCode(str, Enum):
    INVALID_MESSAGE = "INVALID_MESSAGE"
    INVALID_SOURCE = "INVALID_SOURCE"
    INVALID_STATE = "INVALID_STATE"
    UNSUPPORTED_INPUT = "UNSUPPORTED_INPUT"
    CLAIM_GROUNDING_FAILED = "CLAIM_GROUNDING_FAILED"
    PROVIDER_AUTH_FAILED = "PROVIDER_AUTH_FAILED"
    PROVIDER_RATE_LIMITED = "PROVIDER_RATE_LIMITED"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_POLICY_REJECTED = "PROVIDER_POLICY_REJECTED"
    PROVIDER_EXHAUSTED = "PROVIDER_EXHAUSTED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    DEADLINE_EXCEEDED = "DEADLINE_EXCEEDED"
    ARTIFACT_NOT_FOUND = "ARTIFACT_NOT_FOUND"
    ARTIFACT_HASH_MISMATCH = "ARTIFACT_HASH_MISMATCH"
    MEDIA_VALIDATION_FAILED = "MEDIA_VALIDATION_FAILED"
    SIGNATURE_FAILED = "SIGNATURE_FAILED"
    UNKNOWN_SIGNING_KEY = "UNKNOWN_SIGNING_KEY"
    PUBLICATION_FAILED = "PUBLICATION_FAILED"
    RETENTION_CHECK_FAILED = "RETENTION_CHECK_FAILED"
    NOTIFICATION_FAILED = "NOTIFICATION_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


# ---------------------------------------------------------------------------
# Value objects
# ---------------------------------------------------------------------------


class ArtifactRef(BaseModel):
    """3.1 ArtifactRef — shared-contracts.md"""

    model_config = _strict()

    artifact_id: str = Field(..., min_length=1)
    kind: ArtifactKind
    uri: str = Field(..., min_length=1)
    sha256: str = Field(..., min_length=64, max_length=64)
    media_type: str = Field(..., min_length=1)
    size_bytes: int = Field(..., ge=0)
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, v: str) -> str:
        if not _SHA256_RE.match(v):
            raise ValueError("sha256 must be 64 lowercase hex characters")
        return v

    @field_validator("uri")
    @classmethod
    def _validate_uri(cls, v: str) -> str:
        if not _B2_URI_RE.match(v) and not v.startswith("file://"):
            raise ValueError("uri must be b2://<bucket>/<key> or file:// for tests")
        return v


class ProviderAttempt(BaseModel):
    """3.2 ProviderAttempt — shared-contracts.md"""

    model_config = _strict()

    sequence: int = Field(..., ge=1)
    provider: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    status: ProviderAttemptStatus
    latency_ms: int | None = None
    estimated_cost_microusd: int | None = None
    actual_cost_microusd: int | None = None
    error_class: str | None = None
    fallback_from: str | None = None
    external_job_id_hash: str | None = None


class FailureData(BaseModel):
    """3.3 FailureData — shared-contracts.md"""

    model_config = _strict()

    run_id: str = Field(..., min_length=1)
    step_id: str = Field(..., min_length=1)
    stage: str = Field(..., min_length=1)
    code: FailureCode
    retryable: bool
    attempt: int = Field(..., ge=1)
    provider: str | None = None
    safe_message: str = Field(..., min_length=1, max_length=500)
    occurred_at: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Message envelope
# ---------------------------------------------------------------------------


class MessageEnvelope(BaseModel):
    """Section 2 message envelope."""

    model_config = ConfigDict(extra="allow", frozen=False)

    specversion: Literal["1.0"] = "1.0"
    id: str = Field(..., min_length=1)
    type: str = Field(..., min_length=1)
    source: str = Field(..., min_length=1)
    subject: str = Field(..., min_length=1)
    time: str = Field(..., min_length=1)
    datacontenttype: Literal["application/json"] = "application/json"
    correlation_id: str = Field(..., min_length=1)
    causation_id: str | None = None
    traceparent: str | None = None
    attempt: int = Field(default=1, ge=1)
    data: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Generation events — 5.2 / 5.3 / 5.4
# ---------------------------------------------------------------------------


class GenerationRequested(BaseModel):
    """oryn.generation.{modality}.requested.v1 data payload."""

    model_config = _strict()

    run_id: str = Field(..., min_length=1)
    step_id: str = Field(..., min_length=1)
    modality: Literal["script", "image", "voice", "score", "video"]
    idempotency_key: str = Field(..., min_length=1)
    input_hash: str = Field(..., min_length=64, max_length=64)
    source_snapshot: dict[str, Any] | None = None
    input_artifacts: list[ArtifactRef] = Field(default_factory=list)
    policy_version: str = Field(..., min_length=1)
    deadline_at: str = Field(..., min_length=1)
    remaining_budget_microusd: int = Field(..., ge=0)

    @field_validator("input_hash")
    @classmethod
    def _validate_hash(cls, v: str) -> str:
        if not _SHA256_RE.match(v):
            raise ValueError("input_hash must be 64 lowercase hex characters")
        return v


class GenerationCompleted(BaseModel):
    """oryn.generation.{modality}.completed.v1 data payload."""

    model_config = _strict()

    run_id: str = Field(..., min_length=1)
    step_id: str = Field(..., min_length=1)
    modality: Literal["script", "image", "voice", "score", "video"]
    idempotency_key: str = Field(..., min_length=1)
    input_hash: str = Field(..., min_length=64, max_length=64)
    artifact: ArtifactRef
    genblaze_manifest: ArtifactRef
    provider_attempts: list[ProviderAttempt] = Field(default_factory=list)
    actual_cost_microusd: int = Field(..., ge=0)
    completed_at: str = Field(..., min_length=1)


class GenerationFailed(BaseModel):
    """oryn.generation.{modality}.failed.v1 data payload."""

    model_config = _strict()

    idempotency_key: str = Field(..., min_length=1)
    input_hash: str = Field(..., min_length=64, max_length=64)
    failure: FailureData


# ---------------------------------------------------------------------------
# Assembly events — 5.5 / 5.6 / 5.7
# ---------------------------------------------------------------------------


class OutputProfile(BaseModel):
    model_config = _strict()

    name: str = Field(..., min_length=1)
    width: int
    height: int
    max_duration_ms: int
    video_codec: str
    audio_codec: str


class ValidationResult(BaseModel):
    model_config = _strict()

    valid: bool
    duration_ms: float | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    violations: list[str] = Field(default_factory=list)


class AssemblyRequested(BaseModel):
    """oryn.assembly.requested.v1 data payload."""

    model_config = _strict()

    run_id: str = Field(..., min_length=1)
    step_id: str = Field(..., min_length=1)
    idempotency_key: str = Field(..., min_length=1)
    input_set_hash: str = Field(..., min_length=64, max_length=64)
    storyboard: ArtifactRef
    hero_image: ArtifactRef
    narration_audio: ArtifactRef
    background_score: ArtifactRef | None = None
    output_profile: OutputProfile
    deadline_at: str = Field(..., min_length=1)


class AssemblyCompleted(BaseModel):
    """oryn.assembly.completed.v1 data payload."""

    model_config = _strict()

    run_id: str = Field(..., min_length=1)
    step_id: str = Field(..., min_length=1)
    idempotency_key: str = Field(..., min_length=1)
    input_set_hash: str = Field(..., min_length=64, max_length=64)
    release_video: ArtifactRef
    audio_changelog: ArtifactRef | None = None
    ffmpeg_version: str = Field(..., min_length=1)
    filter_graph_sha256: str = Field(..., min_length=64, max_length=64)
    validation: ValidationResult
    completed_at: str = Field(..., min_length=1)


class AssemblyFailed(BaseModel):
    """oryn.assembly.failed.v1 data payload."""

    model_config = _strict()

    idempotency_key: str = Field(..., min_length=1)
    input_set_hash: str = Field(..., min_length=64, max_length=64)
    failure: FailureData

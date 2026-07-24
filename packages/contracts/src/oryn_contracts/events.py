"""Frozen v1 event names and payload models."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import Field, HttpUrl, model_validator

from .types import (
    B2Uri,
    CrossServiceId,
    GitSha,
    MoneyMicrousd,
    Sha256,
    UtcDatetime,
)
from .values import ArtifactRef, FailureData, ProviderAttempt, StrictModel


class EventType(StrEnum):
    RELEASE_DETECTED = "oryn.release.detected.v1"
    GENERATION_SCRIPT_REQUESTED = "oryn.generation.script.requested.v1"
    GENERATION_IMAGE_REQUESTED = "oryn.generation.image.requested.v1"
    GENERATION_VOICE_REQUESTED = "oryn.generation.voice.requested.v1"
    GENERATION_SCORE_REQUESTED = "oryn.generation.score.requested.v1"
    GENERATION_VIDEO_REQUESTED = "oryn.generation.video.requested.v1"
    GENERATION_SCRIPT_COMPLETED = "oryn.generation.script.completed.v1"
    GENERATION_IMAGE_COMPLETED = "oryn.generation.image.completed.v1"
    GENERATION_VOICE_COMPLETED = "oryn.generation.voice.completed.v1"
    GENERATION_SCORE_COMPLETED = "oryn.generation.score.completed.v1"
    GENERATION_VIDEO_COMPLETED = "oryn.generation.video.completed.v1"
    GENERATION_SCRIPT_FAILED = "oryn.generation.script.failed.v1"
    GENERATION_IMAGE_FAILED = "oryn.generation.image.failed.v1"
    GENERATION_VOICE_FAILED = "oryn.generation.voice.failed.v1"
    GENERATION_SCORE_FAILED = "oryn.generation.score.failed.v1"
    GENERATION_VIDEO_FAILED = "oryn.generation.video.failed.v1"
    ASSEMBLY_REQUESTED = "oryn.assembly.requested.v1"
    ASSEMBLY_COMPLETED = "oryn.assembly.completed.v1"
    ASSEMBLY_FAILED = "oryn.assembly.failed.v1"
    PROVENANCE_PREPARE_REQUESTED = "oryn.provenance.prepare.requested.v1"
    PROVENANCE_PREPARED = "oryn.provenance.prepared.v1"
    PROVENANCE_PREPARE_FAILED = "oryn.provenance.prepare.failed.v1"
    RUN_APPROVED = "oryn.run.approved.v1"
    RUN_REJECTED = "oryn.run.rejected.v1"
    PROVENANCE_FINALIZE_REQUESTED = "oryn.provenance.finalize.requested.v1"
    PROVENANCE_FINALIZED = "oryn.provenance.finalized.v1"
    PROVENANCE_FINALIZE_FAILED = "oryn.provenance.finalize.failed.v1"
    PUBLICATION_REQUESTED = "oryn.publication.requested.v1"
    PUBLICATION_COMPLETED = "oryn.publication.completed.v1"
    PUBLICATION_FAILED = "oryn.publication.failed.v1"
    NOTIFICATION_COMPLETED = "oryn.notification.completed.v1"


class ReleaseDetectedData(StrictModel):
    project_id: CrossServiceId
    delivery_id: str = Field(min_length=1, max_length=128)
    github_repository_id: int = Field(gt=0)
    repository_full_name: str = Field(pattern=r"^[^/\s]+/[^/\s]+$")
    github_release_id: int = Field(gt=0)
    tag_name: str = Field(min_length=1, max_length=255)
    commit_sha: GitSha
    release_url: HttpUrl
    source_snapshot: dict[str, Any]
    source_snapshot_uri: B2Uri
    source_snapshot_sha256: Sha256
    published_at: UtcDatetime


Modality = Literal["script", "image", "voice", "score", "video"]


class GenerationRequestedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    modality: Modality
    idempotency_key: str = Field(min_length=1, max_length=512)
    input_hash: Sha256
    source_snapshot: dict[str, Any]
    input_artifacts: list[ArtifactRef]
    policy_version: str = Field(min_length=1)
    deadline_at: UtcDatetime
    remaining_budget_microusd: MoneyMicrousd


class GenerationCompletedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    modality: Modality
    idempotency_key: str = Field(min_length=1, max_length=512)
    input_hash: Sha256
    artifact: ArtifactRef
    genblaze_manifest: ArtifactRef
    provider_attempts: list[ProviderAttempt]
    actual_cost_microusd: MoneyMicrousd
    completed_at: UtcDatetime


class GenerationFailedData(FailureData):
    idempotency_key: str = Field(min_length=1, max_length=512)
    input_hash: Sha256


class OutputProfile(StrictModel):
    name: Literal["web-720p-v1"]
    width: Literal[1280]
    height: Literal[720]
    max_duration_ms: int = Field(gt=0, le=60_000)
    video_codec: Literal["h264"]
    audio_codec: Literal["aac"]


class AssemblyRequestedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    input_set_hash: Sha256
    storyboard: ArtifactRef
    hero_image: ArtifactRef
    narration_audio: ArtifactRef
    background_score: ArtifactRef | None = None
    output_profile: OutputProfile
    deadline_at: UtcDatetime


class MediaValidation(StrictModel):
    valid: bool
    duration_ms: int = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    video_codec: str = Field(min_length=1)
    audio_codec: str = Field(min_length=1)


class AssemblyCompletedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    input_set_hash: Sha256
    release_video: ArtifactRef
    audio_changelog: ArtifactRef | None = None
    ffmpeg_version: str = Field(min_length=1)
    filter_graph_sha256: Sha256
    validation: MediaValidation
    completed_at: UtcDatetime

    @model_validator(mode="after")
    def successful_validation_required(self) -> "AssemblyCompletedData":
        if not self.validation.valid:
            raise ValueError("assembly completion requires valid media")
        return self


class AssemblyFailedData(FailureData):
    idempotency_key: str = Field(min_length=1, max_length=512)
    input_set_hash: Sha256


class PipelineData(StrictModel):
    name: Literal["oryn"]
    version: str = Field(min_length=1)
    source_commit: GitSha


class ProvenancePrepareRequestedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    source_snapshot: dict[str, Any]
    pipeline: PipelineData
    artifacts: list[ArtifactRef]
    genblaze_manifests: list[ArtifactRef]
    artifact_set_hash: Sha256


class ProvenancePreparedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    candidate_manifest: ArtifactRef
    candidate_payload_sha256: Sha256
    verified_artifact_count: int = Field(ge=0)
    prepared_at: UtcDatetime


class ProvenancePrepareFailedData(FailureData):
    idempotency_key: str = Field(min_length=1, max_length=512)
    artifact_set_hash: Sha256


class RunDecisionData(StrictModel):
    run_id: CrossServiceId
    decision: Literal["approved", "rejected"]
    reviewer_id: CrossServiceId
    candidate_payload_sha256: Sha256
    reason: str | None = Field(default=None, min_length=1, max_length=1000)
    decided_at: UtcDatetime

    @model_validator(mode="after")
    def rejection_reason_required(self) -> "RunDecisionData":
        if self.decision == "rejected" and self.reason is None:
            raise ValueError("reason is required for rejection")
        return self


class ApprovalData(StrictModel):
    approval_id: CrossServiceId
    decision: Literal["approved"]
    reviewer_id: CrossServiceId
    candidate_payload_sha256: Sha256
    decided_at: UtcDatetime


class ProvenanceFinalizeRequestedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    candidate_manifest: ArtifactRef
    candidate_payload_sha256: Sha256
    approval: ApprovalData


class ProvenanceFinalizedData(StrictModel):
    run_id: CrossServiceId
    step_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    manifest_id: CrossServiceId
    signed_manifest: ArtifactRef
    detached_signature: ArtifactRef
    final_payload_sha256: Sha256
    key_id: str = Field(min_length=1)
    signature_algorithm: Literal["Ed25519"]
    finalized_at: UtcDatetime


class ProvenanceFinalizeFailedData(FailureData):
    idempotency_key: str = Field(min_length=1, max_length=512)
    candidate_payload_sha256: Sha256


class RetentionRequest(StrictModel):
    mode: Literal["governance", "compliance"]
    retain_until: UtcDatetime


class PublicationRequestedData(StrictModel):
    run_id: CrossServiceId
    publication_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    project_id: CrossServiceId
    tag_name: str = Field(min_length=1, max_length=255)
    signed_manifest: ArtifactRef
    detached_signature: ArtifactRef
    artifacts: list[ArtifactRef]
    retention: RetentionRequest


class RetentionResult(RetentionRequest):
    verified: bool


class PublicationCompletedData(StrictModel):
    run_id: CrossServiceId
    publication_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)
    published_prefix: B2Uri
    published_objects: list[ArtifactRef]
    publication_marker: ArtifactRef
    retention: RetentionResult
    completed_at: UtcDatetime


class PublicationFailedData(FailureData):
    publication_id: CrossServiceId
    idempotency_key: str = Field(min_length=1, max_length=512)


class NotificationCompletedData(StrictModel):
    run_id: CrossServiceId
    publication_id: CrossServiceId
    channel: Literal["slack", "changelog"]
    destination_hash: Sha256
    delivery_attempt: int = Field(ge=1)
    completed_at: UtcDatetime


REQUESTED_TYPES = {
    EventType.GENERATION_SCRIPT_REQUESTED,
    EventType.GENERATION_IMAGE_REQUESTED,
    EventType.GENERATION_VOICE_REQUESTED,
    EventType.GENERATION_SCORE_REQUESTED,
    EventType.GENERATION_VIDEO_REQUESTED,
}
COMPLETED_TYPES = {
    EventType.GENERATION_SCRIPT_COMPLETED,
    EventType.GENERATION_IMAGE_COMPLETED,
    EventType.GENERATION_VOICE_COMPLETED,
    EventType.GENERATION_SCORE_COMPLETED,
    EventType.GENERATION_VIDEO_COMPLETED,
}
FAILED_TYPES = {
    EventType.GENERATION_SCRIPT_FAILED,
    EventType.GENERATION_IMAGE_FAILED,
    EventType.GENERATION_VOICE_FAILED,
    EventType.GENERATION_SCORE_FAILED,
    EventType.GENERATION_VIDEO_FAILED,
}

EVENT_DATA_MODELS: dict[EventType, type[StrictModel]] = {
    EventType.RELEASE_DETECTED: ReleaseDetectedData,
    **{event_type: GenerationRequestedData for event_type in REQUESTED_TYPES},
    **{event_type: GenerationCompletedData for event_type in COMPLETED_TYPES},
    **{event_type: GenerationFailedData for event_type in FAILED_TYPES},
    EventType.ASSEMBLY_REQUESTED: AssemblyRequestedData,
    EventType.ASSEMBLY_COMPLETED: AssemblyCompletedData,
    EventType.ASSEMBLY_FAILED: AssemblyFailedData,
    EventType.PROVENANCE_PREPARE_REQUESTED: ProvenancePrepareRequestedData,
    EventType.PROVENANCE_PREPARED: ProvenancePreparedData,
    EventType.PROVENANCE_PREPARE_FAILED: ProvenancePrepareFailedData,
    EventType.RUN_APPROVED: RunDecisionData,
    EventType.RUN_REJECTED: RunDecisionData,
    EventType.PROVENANCE_FINALIZE_REQUESTED: ProvenanceFinalizeRequestedData,
    EventType.PROVENANCE_FINALIZED: ProvenanceFinalizedData,
    EventType.PROVENANCE_FINALIZE_FAILED: ProvenanceFinalizeFailedData,
    EventType.PUBLICATION_REQUESTED: PublicationRequestedData,
    EventType.PUBLICATION_COMPLETED: PublicationCompletedData,
    EventType.PUBLICATION_FAILED: PublicationFailedData,
    EventType.NOTIFICATION_COMPLETED: NotificationCompletedData,
}

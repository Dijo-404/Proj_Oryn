"""Frozen public HTTP request and view contracts."""

from datetime import datetime
from typing import Any

from pydantic import Field

from .states import RunState
from .types import CrossServiceId, GitSha, Sha256
from .values import ArtifactRef, StrictModel


class ApprovalRequest(StrictModel):
    state_version: int = Field(ge=0)
    candidate_payload_sha256: Sha256


class RejectionRequest(ApprovalRequest):
    reason: str = Field(min_length=1, max_length=1000)


class RetryRequest(StrictModel):
    state_version: int = Field(ge=0)
    failed_stage: str | None = None


class StateVersionRequest(StrictModel):
    state_version: int = Field(ge=0)


class ProgressView(StrictModel):
    completed_steps: int = Field(ge=0)
    total_steps: int = Field(ge=0)


class RunView(StrictModel):
    id: CrossServiceId
    project_id: CrossServiceId
    repository_full_name: str
    github_release_id: int
    tag_name: str
    commit_sha: GitSha
    state: RunState
    state_version: int
    policy_version: str
    progress: ProgressView
    steps: list[dict[str, Any]]
    artifacts: list[ArtifactRef]
    candidate_manifest: ArtifactRef | None
    candidate_payload_sha256: Sha256 | None
    final_manifest: ArtifactRef | None
    approval: dict[str, Any] | None
    failure: dict[str, Any] | None
    estimated_cost_microusd: int = Field(ge=0)
    actual_cost_microusd: int = Field(ge=0)
    publication: dict[str, Any] | None = None
    notification: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class RunPage(StrictModel):
    items: list[RunView]
    next_cursor: str | None


class VerificationView(StrictModel):
    operation_id: CrossServiceId
    run_id: CrossServiceId
    status: str


class ProblemDetails(StrictModel):
    type: str
    title: str
    status: int
    code: str
    detail: str
    request_id: str

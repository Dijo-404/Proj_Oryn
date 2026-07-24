"""Transactional, idempotent orchestration of the frozen Oryn run state."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from oryn_contracts import EventType, MessageEnvelope, RunState, RunView
from oryn_contracts.events import (
    ApprovalData,
    AssemblyCompletedData,
    AssemblyFailedData,
    AssemblyRequestedData,
    GenerationCompletedData,
    GenerationFailedData,
    GenerationRequestedData,
    Modality,
    NotificationCompletedData,
    OutputProfile,
    PipelineData,
    ProvenanceFinalizedData,
    ProvenanceFinalizeFailedData,
    ProvenanceFinalizeRequestedData,
    ProvenancePreparedData,
    ProvenancePrepareFailedData,
    ProvenancePrepareRequestedData,
    PublicationCompletedData,
    PublicationFailedData,
    PublicationRequestedData,
    ReleaseDetectedData,
    RetentionRequest,
    RunDecisionData,
)
from oryn_contracts.states import TERMINAL_STATES
from oryn_contracts.values import ArtifactRef, FailureData, StrictModel
from oryn_platform.ids import new_ulid
from oryn_platform.inbox import claim_message
from oryn_platform.observability import child_traceparent
from oryn_platform.outbox import OutboxState
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oryn_workflow.domain.costs import can_reserve, remaining_budget
from oryn_workflow.domain.exceptions import WorkflowError
from oryn_workflow.domain.policies import WorkflowPolicy
from oryn_workflow.domain.states import retry_target
from oryn_workflow.domain.transitions import move_run, retry_run
from oryn_workflow.persistence.models import (
    Approval,
    IdempotencyRecord,
    InboxMessage,
    OutboxEvent,
    Run,
    RunFailure,
    RunStep,
)
from oryn_workflow.projections import run_view

GENERATION_REQUEST_TYPES = {
    "script": EventType.GENERATION_SCRIPT_REQUESTED,
    "image": EventType.GENERATION_IMAGE_REQUESTED,
    "voice": EventType.GENERATION_VOICE_REQUESTED,
    "score": EventType.GENERATION_SCORE_REQUESTED,
    "video": EventType.GENERATION_VIDEO_REQUESTED,
}
GENERATION_STEPS = frozenset({"image", "voice", "score", "video"})


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def _json_compatible(value: Any) -> Any:
    return json.loads(
        json.dumps(
            value,
            default=lambda item: (
                item.astimezone(UTC).isoformat().replace("+00:00", "Z")
                if isinstance(item, datetime)
                else str(item)
            ),
        )
    )


def _restore_run_view(value: dict[str, Any]) -> dict[str, Any]:
    return RunView.model_validate_json(json.dumps(value)).model_dump()


def _now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class WorkflowEngine:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        policy: WorkflowPolicy,
    ) -> None:
        self.session_factory = session_factory
        self.policy = policy

    async def handle(self, envelope: MessageEnvelope, payload: StrictModel) -> None:
        async with self.session_factory() as session, session.begin():
            if not await claim_message(session, InboxMessage, envelope.id):
                return
            event_type = EventType(envelope.type)
            if event_type is EventType.RELEASE_DETECTED:
                await self._release_detected(
                    session, envelope, ReleaseDetectedData.model_validate(payload)
                )
            elif event_type is EventType.GENERATION_SCRIPT_COMPLETED:
                await self._script_completed(
                    session, envelope, GenerationCompletedData.model_validate(payload)
                )
            elif event_type in {
                EventType.GENERATION_IMAGE_COMPLETED,
                EventType.GENERATION_VOICE_COMPLETED,
                EventType.GENERATION_SCORE_COMPLETED,
                EventType.GENERATION_VIDEO_COMPLETED,
            }:
                await self._generation_completed(
                    session, envelope, GenerationCompletedData.model_validate(payload)
                )
            elif event_type in {
                EventType.GENERATION_SCRIPT_FAILED,
                EventType.GENERATION_IMAGE_FAILED,
                EventType.GENERATION_VOICE_FAILED,
                EventType.GENERATION_SCORE_FAILED,
                EventType.GENERATION_VIDEO_FAILED,
            }:
                await self._generation_failed(
                    session, envelope, GenerationFailedData.model_validate(payload)
                )
            elif event_type is EventType.ASSEMBLY_COMPLETED:
                await self._assembly_completed(
                    session, envelope, AssemblyCompletedData.model_validate(payload)
                )
            elif event_type is EventType.ASSEMBLY_FAILED:
                await self._record_failure(
                    session, AssemblyFailedData.model_validate(payload), RunState.ASSEMBLING
                )
            elif event_type is EventType.PROVENANCE_PREPARED:
                await self._provenance_prepared(
                    session, ProvenancePreparedData.model_validate(payload)
                )
            elif event_type is EventType.PROVENANCE_PREPARE_FAILED:
                await self._record_failure(
                    session,
                    ProvenancePrepareFailedData.model_validate(payload),
                    RunState.PROVENANCE_PREPARING,
                )
            elif event_type is EventType.PROVENANCE_FINALIZED:
                await self._provenance_finalized(
                    session, envelope, ProvenanceFinalizedData.model_validate(payload)
                )
            elif event_type is EventType.PROVENANCE_FINALIZE_FAILED:
                await self._record_failure(
                    session,
                    ProvenanceFinalizeFailedData.model_validate(payload),
                    RunState.PROVENANCE_SIGNING,
                )
            elif event_type is EventType.PUBLICATION_COMPLETED:
                await self._publication_completed(
                    session, PublicationCompletedData.model_validate(payload)
                )
            elif event_type is EventType.PUBLICATION_FAILED:
                await self._record_failure(
                    session, PublicationFailedData.model_validate(payload), RunState.PUBLISHING
                )
            elif event_type is EventType.NOTIFICATION_COMPLETED:
                await self._notification_completed(
                    session, NotificationCompletedData.model_validate(payload)
                )
            else:
                raise WorkflowError("INVALID_MESSAGE", f"unhandled event type {event_type}", 422)

    def _emit(
        self,
        session: AsyncSession,
        event_type: EventType,
        run: Run,
        data: StrictModel,
        *,
        causation_id: str,
        traceparent: str | None,
    ) -> None:
        event_id = new_ulid()
        envelope = MessageEnvelope(
            id=event_id,
            type=event_type.value,
            source="workflow-service",
            subject=f"run/{run.id}",
            time=_now(),
            correlation_id=run.id,
            causation_id=causation_id,
            traceparent=child_traceparent(traceparent),
            data=data.model_dump(mode="json"),
        )
        session.add(
            OutboxEvent(
                event_id=event_id,
                event_type=event_type.value,
                payload=envelope.model_dump(mode="json"),
                state=OutboxState.PENDING.value,
                attempts=0,
                next_attempt_at=_now(),
            )
        )

    async def _release_detected(
        self,
        session: AsyncSession,
        envelope: MessageEnvelope,
        payload: ReleaseDetectedData,
    ) -> None:
        existing = await session.scalar(
            select(Run).where(
                Run.project_id == payload.project_id,
                Run.github_release_id == payload.github_release_id,
                Run.commit_sha == payload.commit_sha,
            )
        )
        if existing is not None:
            return
        now = _now()
        run = Run(
            id=new_ulid(),
            project_id=payload.project_id,
            repository_full_name=payload.repository_full_name,
            github_release_id=payload.github_release_id,
            tag_name=payload.tag_name,
            commit_sha=payload.commit_sha,
            source_snapshot=payload.source_snapshot,
            source_snapshot_uri=payload.source_snapshot_uri,
            source_snapshot_sha256=payload.source_snapshot_sha256,
            state=RunState.RECEIVED.value,
            state_version=0,
            policy_version=self.policy.version,
            estimated_cost_microusd=0,
            actual_cost_microusd=0,
            deadline_at=now + timedelta(seconds=self.policy.maximum_runtime_seconds),
            artifacts=[],
            genblaze_manifests=[],
            created_at=now,
            updated_at=now,
        )
        session.add(run)
        await session.flush()
        self._dispatch_generation(
            session,
            run,
            "script",
            input_hash=payload.source_snapshot_sha256,
            source_snapshot=payload.source_snapshot,
            input_artifacts=[],
            causation_id=envelope.id,
            traceparent=envelope.traceparent,
        )
        move_run(run, RunState.SCRIPTING)

    def _reserve(self, run: Run, modality: str) -> None:
        estimate = self.policy.estimated_costs[modality]
        if not can_reserve(
            self.policy.maximum_cost_microusd,
            run.estimated_cost_microusd,
            run.actual_cost_microusd,
            estimate,
        ):
            raise WorkflowError(
                "BUDGET_EXCEEDED",
                f"Insufficient run budget for {modality}.",
            )
        run.estimated_cost_microusd += estimate

    def _dispatch_generation(
        self,
        session: AsyncSession,
        run: Run,
        modality: str,
        *,
        input_hash: str,
        source_snapshot: dict[str, Any],
        input_artifacts: list[ArtifactRef],
        causation_id: str,
        traceparent: str | None,
        attempt_count: int = 1,
    ) -> RunStep:
        self._reserve(run, modality)
        step = RunStep(
            id=new_ulid(),
            run_id=run.id,
            step_type=modality,
            state="REQUESTED",
            input_hash=input_hash,
            idempotency_key=(
                f"{run.id}:{modality}:{input_hash}:{self.policy.version}:attempt-{attempt_count}"
            ),
            attempt_count=attempt_count,
            required=modality != "score",
            started_at=_now(),
        )
        session.add(step)
        request = GenerationRequestedData(
            run_id=run.id,
            step_id=step.id,
            modality=cast(Modality, modality),
            idempotency_key=step.idempotency_key,
            input_hash=input_hash,
            source_snapshot=source_snapshot,
            input_artifacts=input_artifacts,
            policy_version=self.policy.version,
            deadline_at=_as_utc(run.deadline_at),
            remaining_budget_microusd=remaining_budget(
                self.policy.maximum_cost_microusd,
                run.estimated_cost_microusd,
                run.actual_cost_microusd,
            ),
        )
        self._emit(
            session,
            GENERATION_REQUEST_TYPES[modality],
            run,
            request,
            causation_id=causation_id,
            traceparent=traceparent,
        )
        return step

    async def _require_active_run(
        self, session: AsyncSession, run_id: str, expected: RunState
    ) -> Run | None:
        run = await session.get(Run, run_id, with_for_update=True)
        if run is None:
            raise WorkflowError("INVALID_MESSAGE", "Result references an unknown run.", 422)
        if RunState(run.state) in TERMINAL_STATES:
            return None
        if run.state != expected.value:
            raise WorkflowError(
                "INVALID_STATE",
                f"Result expected {expected.value}, but run is {run.state}.",
                422,
            )
        return run

    async def _require_step(
        self,
        session: AsyncSession,
        *,
        run_id: str,
        step_id: str,
        input_hash: str,
        idempotency_key: str,
    ) -> RunStep:
        step = await session.get(RunStep, step_id, with_for_update=True)
        if (
            step is None
            or step.run_id != run_id
            or step.input_hash != input_hash
            or step.idempotency_key != idempotency_key
        ):
            raise WorkflowError(
                "INVALID_MESSAGE", "Result does not match the dispatched step.", 422
            )
        return step

    @staticmethod
    def _append_artifact(run: Run, artifact: ArtifactRef) -> None:
        value = artifact.model_dump(mode="json")
        if not any(item["artifact_id"] == value["artifact_id"] for item in run.artifacts):
            run.artifacts = [*run.artifacts, value]

    @staticmethod
    def _append_evidence(run: Run, artifact: ArtifactRef) -> None:
        value = artifact.model_dump(mode="json")
        if not any(item["artifact_id"] == value["artifact_id"] for item in run.genblaze_manifests):
            run.genblaze_manifests = [*run.genblaze_manifests, value]

    async def _script_completed(
        self,
        session: AsyncSession,
        envelope: MessageEnvelope,
        payload: GenerationCompletedData,
    ) -> None:
        if payload.modality != "script":
            raise WorkflowError("INVALID_MESSAGE", "Script event has non-script modality.", 422)
        run = await self._require_active_run(session, payload.run_id, RunState.SCRIPTING)
        if run is None:
            return
        step = await self._require_step(
            session,
            run_id=payload.run_id,
            step_id=payload.step_id,
            input_hash=payload.input_hash,
            idempotency_key=payload.idempotency_key,
        )
        self._complete_generation_step(run, step, payload)
        storyboard = payload.artifact
        modalities = ["image", "voice"]
        if self.policy.score_enabled:
            modalities.append("score")
        if self.policy.video_enabled:
            modalities.append("video")
        generation_input_hash = _canonical_hash(
            [{"artifact_id": storyboard.artifact_id, "sha256": storyboard.sha256}]
        )
        try:
            for modality in modalities:
                self._dispatch_generation(
                    session,
                    run,
                    modality,
                    input_hash=generation_input_hash,
                    source_snapshot={},
                    input_artifacts=[storyboard],
                    causation_id=envelope.id,
                    traceparent=envelope.traceparent,
                )
        except WorkflowError:
            await self._fail_without_event(
                session,
                run,
                step,
                stage=RunState.GENERATING,
                code="BUDGET_EXCEEDED",
                safe_message="The remaining run budget cannot cover required media.",
            )
            return
        move_run(run, RunState.GENERATING)

    def _complete_generation_step(
        self, run: Run, step: RunStep, payload: GenerationCompletedData
    ) -> None:
        if step.state == "COMPLETED":
            return
        if step.step_type != payload.modality:
            raise WorkflowError("INVALID_MESSAGE", "Result modality does not match step.", 422)
        step.state = "COMPLETED"
        step.output_artifact = payload.artifact.model_dump(mode="json")
        step.evidence_artifact = payload.genblaze_manifest.model_dump(mode="json")
        step.finished_at = payload.completed_at
        if payload.provider_attempts:
            last = payload.provider_attempts[-1]
            step.provider = last.provider
            step.model = last.model
        step.actual_cost_microusd = payload.actual_cost_microusd
        run.actual_cost_microusd += payload.actual_cost_microusd
        self._append_artifact(run, payload.artifact)
        self._append_evidence(run, payload.genblaze_manifest)

    async def _generation_completed(
        self,
        session: AsyncSession,
        envelope: MessageEnvelope,
        payload: GenerationCompletedData,
    ) -> None:
        if payload.modality not in GENERATION_STEPS:
            raise WorkflowError("INVALID_MESSAGE", "Media result has invalid modality.", 422)
        run = await self._require_active_run(session, payload.run_id, RunState.GENERATING)
        if run is None:
            return
        step = await self._require_step(
            session,
            run_id=payload.run_id,
            step_id=payload.step_id,
            input_hash=payload.input_hash,
            idempotency_key=payload.idempotency_key,
        )
        self._complete_generation_step(run, step, payload)
        await self._maybe_dispatch_assembly(session, run, envelope.id, envelope.traceparent)

    async def _generation_failed(
        self,
        session: AsyncSession,
        envelope: MessageEnvelope,
        payload: GenerationFailedData,
    ) -> None:
        run = await session.get(Run, payload.run_id, with_for_update=True)
        if run is None or RunState(run.state) in TERMINAL_STATES:
            return
        step = await self._require_step(
            session,
            run_id=payload.run_id,
            step_id=payload.step_id,
            input_hash=payload.input_hash,
            idempotency_key=payload.idempotency_key,
        )
        if step.step_type == "score" and run.state == RunState.GENERATING.value:
            step.state = "SKIPPED"
            step.error_code = payload.code
            step.finished_at = payload.occurred_at
            await self._maybe_dispatch_assembly(session, run, envelope.id, envelope.traceparent)
            return
        expected = RunState.SCRIPTING if step.step_type == "script" else RunState.GENERATING
        await self._record_failure(session, payload, expected)

    async def _generation_steps(self, session: AsyncSession, run_id: str) -> list[RunStep]:
        return list(
            (
                await session.scalars(
                    select(RunStep).where(
                        RunStep.run_id == run_id,
                        RunStep.step_type.in_(GENERATION_STEPS),
                    )
                )
            ).all()
        )

    async def _maybe_dispatch_assembly(
        self,
        session: AsyncSession,
        run: Run,
        causation_id: str,
        traceparent: str | None,
    ) -> None:
        steps = await self._generation_steps(session, run.id)
        if not steps or any(step.state not in {"COMPLETED", "SKIPPED"} for step in steps):
            return
        if any(step.required and step.state != "COMPLETED" for step in steps):
            return
        await self._create_assembly_command(
            session,
            run,
            causation_id=causation_id,
            traceparent=traceparent,
        )
        move_run(run, RunState.ASSEMBLING)

    def _artifact(self, run: Run, kind: str) -> ArtifactRef:
        try:
            return ArtifactRef.model_validate(
                next(item for item in run.artifacts if item["kind"] == kind)
            )
        except StopIteration as exc:
            raise WorkflowError(
                "INVALID_STATE", f"Run is missing required artifact {kind}.", 422
            ) from exc

    async def _create_assembly_command(
        self,
        session: AsyncSession,
        run: Run,
        *,
        causation_id: str,
        traceparent: str | None,
        attempt_count: int = 1,
    ) -> RunStep:
        storyboard = self._artifact(run, "storyboard")
        hero = self._artifact(run, "hero_image")
        narration = self._artifact(run, "narration_audio")
        score_value = next(
            (item for item in run.artifacts if item["kind"] == "background_score"), None
        )
        score = ArtifactRef.model_validate(score_value) if score_value else None
        inputs = [storyboard, hero, narration, *([score] if score else [])]
        input_hash = _canonical_hash(
            sorted(
                ({"artifact_id": item.artifact_id, "sha256": item.sha256} for item in inputs),
                key=lambda value: value["artifact_id"],
            )
        )
        step = RunStep(
            id=new_ulid(),
            run_id=run.id,
            step_type="assembly",
            state="REQUESTED",
            input_hash=input_hash,
            idempotency_key=f"{run.id}:assembly:{input_hash}:web-720p-v1:attempt-{attempt_count}",
            attempt_count=attempt_count,
            required=True,
            started_at=_now(),
        )
        session.add(step)
        request = AssemblyRequestedData(
            run_id=run.id,
            step_id=step.id,
            idempotency_key=step.idempotency_key,
            input_set_hash=input_hash,
            storyboard=storyboard,
            hero_image=hero,
            narration_audio=narration,
            background_score=score,
            output_profile=OutputProfile(
                name="web-720p-v1",
                width=1280,
                height=720,
                max_duration_ms=60_000,
                video_codec="h264",
                audio_codec="aac",
            ),
            deadline_at=_as_utc(run.deadline_at),
        )
        self._emit(
            session,
            EventType.ASSEMBLY_REQUESTED,
            run,
            request,
            causation_id=causation_id,
            traceparent=traceparent,
        )
        return step

    async def _assembly_completed(
        self,
        session: AsyncSession,
        envelope: MessageEnvelope,
        payload: AssemblyCompletedData,
    ) -> None:
        run = await self._require_active_run(session, payload.run_id, RunState.ASSEMBLING)
        if run is None:
            return
        step = await self._require_step(
            session,
            run_id=payload.run_id,
            step_id=payload.step_id,
            input_hash=payload.input_set_hash,
            idempotency_key=payload.idempotency_key,
        )
        step.state = "COMPLETED"
        step.output_artifact = payload.release_video.model_dump(mode="json")
        step.finished_at = payload.completed_at
        self._append_artifact(run, payload.release_video)
        if payload.audio_changelog is not None:
            self._append_artifact(run, payload.audio_changelog)
        await self._create_provenance_prepare_command(
            session,
            run,
            causation_id=envelope.id,
            traceparent=envelope.traceparent,
        )
        move_run(run, RunState.PROVENANCE_PREPARING)

    async def _create_provenance_prepare_command(
        self,
        session: AsyncSession,
        run: Run,
        *,
        causation_id: str,
        traceparent: str | None,
        attempt_count: int = 1,
    ) -> RunStep:
        artifacts = [ArtifactRef.model_validate(item) for item in run.artifacts]
        evidence = [ArtifactRef.model_validate(item) for item in run.genblaze_manifests]
        artifact_set_hash = _canonical_hash(
            sorted(
                (
                    {"artifact_id": item.artifact_id, "sha256": item.sha256}
                    for item in [*artifacts, *evidence]
                ),
                key=lambda value: value["artifact_id"],
            )
        )
        step = RunStep(
            id=new_ulid(),
            run_id=run.id,
            step_type="provenance_prepare",
            state="REQUESTED",
            input_hash=artifact_set_hash,
            idempotency_key=(
                f"{run.id}:provenance-prepare:{artifact_set_hash}:schema-v1:attempt-{attempt_count}"
            ),
            attempt_count=attempt_count,
            required=True,
            started_at=_now(),
        )
        session.add(step)
        request = ProvenancePrepareRequestedData(
            run_id=run.id,
            step_id=step.id,
            idempotency_key=step.idempotency_key,
            source_snapshot=run.source_snapshot,
            pipeline=PipelineData(
                name="oryn",
                version=self.policy.version,
                source_commit=self.policy.source_commit,
            ),
            artifacts=artifacts,
            genblaze_manifests=evidence,
            artifact_set_hash=artifact_set_hash,
        )
        self._emit(
            session,
            EventType.PROVENANCE_PREPARE_REQUESTED,
            run,
            request,
            causation_id=causation_id,
            traceparent=traceparent,
        )
        return step

    async def _provenance_prepared(
        self,
        session: AsyncSession,
        payload: ProvenancePreparedData,
    ) -> None:
        run = await self._require_active_run(session, payload.run_id, RunState.PROVENANCE_PREPARING)
        if run is None:
            return
        step = await session.get(RunStep, payload.step_id, with_for_update=True)
        if (
            step is None
            or step.run_id != run.id
            or step.idempotency_key != payload.idempotency_key
            or step.step_type != "provenance_prepare"
        ):
            raise WorkflowError("INVALID_MESSAGE", "Candidate does not match its step.", 422)
        step.state = "COMPLETED"
        step.output_artifact = payload.candidate_manifest.model_dump(mode="json")
        step.finished_at = payload.prepared_at
        run.candidate_manifest = payload.candidate_manifest.model_dump(mode="json")
        run.candidate_payload_sha256 = payload.candidate_payload_sha256
        self._append_artifact(run, payload.candidate_manifest)
        move_run(run, RunState.AWAITING_APPROVAL)

    async def _provenance_finalized(
        self,
        session: AsyncSession,
        envelope: MessageEnvelope,
        payload: ProvenanceFinalizedData,
    ) -> None:
        run = await self._require_active_run(session, payload.run_id, RunState.PROVENANCE_SIGNING)
        if run is None:
            return
        step = await session.get(RunStep, payload.step_id, with_for_update=True)
        if (
            step is None
            or step.run_id != run.id
            or step.idempotency_key != payload.idempotency_key
            or step.step_type != "provenance_finalize"
        ):
            raise WorkflowError("INVALID_MESSAGE", "Final manifest does not match its step.", 422)
        approval = await session.scalar(select(Approval).where(Approval.run_id == run.id))
        if approval is None or approval.decision != "approved":
            raise WorkflowError("INVALID_STATE", "Finalization has no approval record.", 422)
        step.state = "COMPLETED"
        step.output_artifact = payload.signed_manifest.model_dump(mode="json")
        step.evidence_artifact = payload.detached_signature.model_dump(mode="json")
        step.finished_at = payload.finalized_at
        run.final_manifest = payload.signed_manifest.model_dump(mode="json")
        run.detached_signature = payload.detached_signature.model_dump(mode="json")
        self._append_artifact(run, payload.signed_manifest)
        self._append_artifact(run, payload.detached_signature)
        await self._create_publication_command(
            session,
            run,
            causation_id=envelope.id,
            traceparent=envelope.traceparent,
        )
        move_run(run, RunState.PUBLISHING)

    async def _create_publication_command(
        self,
        session: AsyncSession,
        run: Run,
        *,
        causation_id: str,
        traceparent: str | None,
    ) -> None:
        if run.final_manifest is None or run.detached_signature is None:
            raise WorkflowError("INVALID_STATE", "Run has no finalized provenance.", 422)
        signed = ArtifactRef.model_validate(run.final_manifest)
        signature = ArtifactRef.model_validate(run.detached_signature)
        publication_id = run.publication_id or new_ulid()
        run.publication_id = publication_id
        idempotency_key = f"{run.id}:publication:{signed.sha256}:b2-published-v1"
        request = PublicationRequestedData(
            run_id=run.id,
            publication_id=publication_id,
            idempotency_key=idempotency_key,
            project_id=run.project_id,
            tag_name=run.tag_name,
            signed_manifest=signed,
            detached_signature=signature,
            artifacts=[
                ArtifactRef.model_validate(item)
                for item in run.artifacts
                if item["kind"]
                not in {"manifest_candidate", "signed_manifest", "detached_signature"}
            ],
            retention=RetentionRequest(
                mode="compliance",
                retain_until=_now() + timedelta(hours=24),
            ),
        )
        self._emit(
            session,
            EventType.PUBLICATION_REQUESTED,
            run,
            request,
            causation_id=causation_id,
            traceparent=traceparent,
        )

    async def _publication_completed(
        self,
        session: AsyncSession,
        payload: PublicationCompletedData,
    ) -> None:
        run = await self._require_active_run(session, payload.run_id, RunState.PUBLISHING)
        if run is None:
            return
        if run.publication_id != payload.publication_id or not payload.retention.verified:
            raise WorkflowError(
                "INVALID_MESSAGE",
                "Publication identity or retention verification is invalid.",
                422,
            )
        run.publication = payload.model_dump(mode="json")
        run.published_at = payload.completed_at
        move_run(run, RunState.PUBLISHED)

    async def _notification_completed(
        self,
        session: AsyncSession,
        payload: NotificationCompletedData,
    ) -> None:
        run = await session.get(Run, payload.run_id, with_for_update=True)
        if run is None or run.publication_id != payload.publication_id:
            raise WorkflowError("INVALID_MESSAGE", "Unknown publication notification.", 422)
        run.notification = payload.model_dump(mode="json")
        run.updated_at = _now()

    async def _record_failure(
        self,
        session: AsyncSession,
        payload: FailureData,
        expected: RunState,
    ) -> None:
        run = await session.get(Run, payload.run_id, with_for_update=True)
        if run is None or RunState(run.state) in TERMINAL_STATES:
            return
        if run.state != expected.value:
            raise WorkflowError(
                "INVALID_STATE",
                f"Failure expected {expected.value}, but run is {run.state}.",
                422,
            )
        step = await session.get(RunStep, payload.step_id, with_for_update=True)
        if step is not None:
            step.state = "FAILED"
            step.error_code = payload.code
            step.finished_at = payload.occurred_at
        await self._fail_without_event(
            session,
            run,
            step,
            stage=expected,
            code=payload.code,
            safe_message=payload.safe_message,
            retryable=payload.retryable,
            occurred_at=payload.occurred_at,
        )

    async def _fail_without_event(
        self,
        session: AsyncSession,
        run: Run,
        step: RunStep | None,
        *,
        stage: RunState,
        code: str,
        safe_message: str,
        retryable: bool = False,
        occurred_at: datetime | None = None,
    ) -> None:
        run.failed_stage = stage.value
        move_run(run, RunState.FAILED)
        session.add(
            RunFailure(
                id=new_ulid(),
                run_id=run.id,
                step_id=step.id if step else new_ulid(),
                stage=stage.value,
                code=code,
                retryable=retryable,
                safe_message=safe_message,
                occurred_at=occurred_at or _now(),
            )
        )

    async def decide(
        self,
        run_id: str,
        *,
        decision: Literal["approved", "rejected"],
        reviewer_id: str,
        state_version: int,
        candidate_payload_sha256: str,
        idempotency_key: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        body = {
            "decision": decision,
            "reviewer_id": reviewer_id,
            "state_version": state_version,
            "candidate_payload_sha256": candidate_payload_sha256,
            "reason": reason,
        }
        request_hash = _canonical_hash(body)
        scope = f"run:{run_id}:decision"
        async with self.session_factory() as session, session.begin():
            prior = await session.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.scope == scope,
                    IdempotencyRecord.idempotency_key == idempotency_key,
                )
            )
            if prior is not None:
                if prior.request_sha256 != request_hash:
                    raise WorkflowError(
                        "IDEMPOTENCY_CONFLICT",
                        "The idempotency key was already used with a different request.",
                    )
                if prior.response is not None:
                    return _restore_run_view(prior.response)
            run = await session.get(Run, run_id, with_for_update=True)
            if run is None:
                raise WorkflowError("NOT_FOUND", "Run was not found.", 404)
            if run.state != RunState.AWAITING_APPROVAL.value:
                raise WorkflowError("INVALID_STATE", "The run is not awaiting approval.")
            if run.state_version != state_version:
                raise WorkflowError(
                    "STATE_VERSION_CONFLICT",
                    "The run changed after the reviewer loaded it.",
                )
            if (
                run.candidate_payload_sha256 != candidate_payload_sha256
                or run.candidate_manifest is None
            ):
                raise WorkflowError(
                    "CANDIDATE_HASH_CONFLICT",
                    "The reviewed candidate hash is stale or incorrect.",
                )
            if decision not in {"approved", "rejected"}:
                raise WorkflowError(
                    "INVALID_DECISION", "Decision must be approved or rejected.", 422
                )
            if decision == "rejected" and (reason is None or not 1 <= len(reason) <= 1000):
                raise WorkflowError(
                    "INVALID_REASON",
                    "A rejection reason between 1 and 1000 characters is required.",
                    422,
                )
            record = prior or IdempotencyRecord(
                id=new_ulid(),
                scope=scope,
                idempotency_key=idempotency_key,
                request_sha256=request_hash,
            )
            if prior is None:
                session.add(record)
            approval = Approval(
                id=new_ulid(),
                run_id=run.id,
                decision=decision,
                reviewer_id=reviewer_id,
                reason=reason,
                candidate_payload_sha256=candidate_payload_sha256,
                decided_at=_now(),
                idempotency_key=idempotency_key,
            )
            session.add(approval)
            decision_event = RunDecisionData(
                run_id=run.id,
                decision=decision,
                reviewer_id=reviewer_id,
                candidate_payload_sha256=candidate_payload_sha256,
                reason=reason,
                decided_at=approval.decided_at,
            )
            event_type = (
                EventType.RUN_APPROVED if decision == "approved" else EventType.RUN_REJECTED
            )
            self._emit(
                session,
                event_type,
                run,
                decision_event,
                causation_id=idempotency_key,
                traceparent=None,
            )
            if decision == "approved":
                move_run(run, RunState.PROVENANCE_SIGNING)
                step = RunStep(
                    id=new_ulid(),
                    run_id=run.id,
                    step_type="provenance_finalize",
                    state="REQUESTED",
                    input_hash=candidate_payload_sha256,
                    idempotency_key=(
                        f"{run.id}:provenance-finalize:{candidate_payload_sha256}:{approval.id}"
                    ),
                    attempt_count=1,
                    required=True,
                    started_at=_now(),
                )
                session.add(step)
                request = ProvenanceFinalizeRequestedData(
                    run_id=run.id,
                    step_id=step.id,
                    idempotency_key=step.idempotency_key,
                    candidate_manifest=ArtifactRef.model_validate(run.candidate_manifest),
                    candidate_payload_sha256=candidate_payload_sha256,
                    approval=ApprovalData(
                        approval_id=approval.id,
                        decision="approved",
                        reviewer_id=reviewer_id,
                        candidate_payload_sha256=candidate_payload_sha256,
                        decided_at=approval.decided_at,
                    ),
                )
                self._emit(
                    session,
                    EventType.PROVENANCE_FINALIZE_REQUESTED,
                    run,
                    request,
                    causation_id=idempotency_key,
                    traceparent=None,
                )
            else:
                move_run(run, RunState.REJECTED)
            result = await run_view(session, run)
            record.response = _json_compatible(result)
            return result

    async def cancel(
        self,
        run_id: str,
        *,
        state_version: int,
        idempotency_key: str,
    ) -> dict[str, Any]:
        return await self._state_command(
            run_id,
            command="cancel",
            state_version=state_version,
            idempotency_key=idempotency_key,
        )

    async def retry(
        self,
        run_id: str,
        *,
        state_version: int,
        idempotency_key: str,
        failed_stage: str | None,
    ) -> dict[str, Any]:
        return await self._state_command(
            run_id,
            command="retry",
            state_version=state_version,
            idempotency_key=idempotency_key,
            requested_failed_stage=failed_stage,
        )

    async def _state_command(
        self,
        run_id: str,
        *,
        command: str,
        state_version: int,
        idempotency_key: str,
        requested_failed_stage: str | None = None,
    ) -> dict[str, Any]:
        body = {
            "command": command,
            "state_version": state_version,
            "failed_stage": requested_failed_stage,
        }
        request_hash = _canonical_hash(body)
        scope = f"run:{run_id}:{command}"
        async with self.session_factory() as session, session.begin():
            prior = await session.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.scope == scope,
                    IdempotencyRecord.idempotency_key == idempotency_key,
                )
            )
            if prior is not None:
                if prior.request_sha256 != request_hash:
                    raise WorkflowError(
                        "IDEMPOTENCY_CONFLICT",
                        "The idempotency key was already used with a different request.",
                    )
                if prior.response is not None:
                    return _restore_run_view(prior.response)
            run = await session.get(Run, run_id, with_for_update=True)
            if run is None:
                raise WorkflowError("NOT_FOUND", "Run was not found.", 404)
            if run.state_version != state_version:
                raise WorkflowError(
                    "STATE_VERSION_CONFLICT",
                    "The run changed after the command was prepared.",
                )
            record = prior or IdempotencyRecord(
                id=new_ulid(),
                scope=scope,
                idempotency_key=idempotency_key,
                request_sha256=request_hash,
            )
            if prior is None:
                session.add(record)
            if command == "cancel":
                try:
                    move_run(run, RunState.CANCELLED)
                except ValueError as exc:
                    raise WorkflowError("INVALID_STATE", "The run cannot be cancelled.") from exc
            elif command == "retry":
                if run.state != RunState.FAILED.value:
                    raise WorkflowError("INVALID_STATE", "Only a failed run can retry.")
                if (
                    requested_failed_stage is not None
                    and requested_failed_stage != run.failed_stage
                ):
                    raise WorkflowError(
                        "FAILED_STAGE_CONFLICT",
                        "The requested failed stage does not match the stored failure.",
                    )
                target = retry_target(run.failed_stage)
                prior_stage = run.failed_stage
                retry_run(run, target)
                await self._dispatch_retry(
                    session,
                    run,
                    target=target,
                    prior_stage=prior_stage,
                    causation_id=idempotency_key,
                )
            else:
                raise WorkflowError("INVALID_COMMAND", "Unsupported state command.", 422)
            result = await run_view(session, run)
            record.response = _json_compatible(result)
            return result

    async def _dispatch_retry(
        self,
        session: AsyncSession,
        run: Run,
        *,
        target: RunState,
        prior_stage: str | None,
        causation_id: str,
    ) -> None:
        if target is RunState.SCRIPTING:
            latest = await self._latest_step(session, run.id, "script")
            self._dispatch_generation(
                session,
                run,
                "script",
                input_hash=run.source_snapshot_sha256,
                source_snapshot=run.source_snapshot,
                input_artifacts=[],
                causation_id=causation_id,
                traceparent=None,
                attempt_count=(latest.attempt_count + 1 if latest else 1),
            )
        elif target is RunState.GENERATING:
            failed = await session.scalar(
                select(RunStep)
                .where(
                    RunStep.run_id == run.id,
                    RunStep.step_type.in_(GENERATION_STEPS),
                    RunStep.state == "FAILED",
                )
                .order_by(RunStep.attempt_count.desc())
                .limit(1)
            )
            if failed is None:
                raise WorkflowError("INVALID_STATE", "No failed generation step can be retried.")
            storyboard = self._artifact(run, "storyboard")
            self._dispatch_generation(
                session,
                run,
                failed.step_type,
                input_hash=failed.input_hash,
                source_snapshot={},
                input_artifacts=[storyboard],
                causation_id=causation_id,
                traceparent=None,
                attempt_count=failed.attempt_count + 1,
            )
        elif target is RunState.ASSEMBLING:
            latest = await self._latest_step(session, run.id, "assembly")
            await self._create_assembly_command(
                session,
                run,
                causation_id=causation_id,
                traceparent=None,
                attempt_count=(latest.attempt_count + 1 if latest else 1),
            )
        elif target is RunState.PROVENANCE_PREPARING:
            latest = await self._latest_step(session, run.id, "provenance_prepare")
            await self._create_provenance_prepare_command(
                session,
                run,
                causation_id=causation_id,
                traceparent=None,
                attempt_count=(latest.attempt_count + 1 if latest else 1),
            )
        elif target is RunState.PROVENANCE_SIGNING:
            approval = await session.scalar(select(Approval).where(Approval.run_id == run.id))
            if approval is None or run.candidate_manifest is None:
                raise WorkflowError("INVALID_STATE", "Signing retry has no approval candidate.")
            latest = await self._latest_step(session, run.id, "provenance_finalize")
            attempt = latest.attempt_count + 1 if latest else 1
            step = RunStep(
                id=new_ulid(),
                run_id=run.id,
                step_type="provenance_finalize",
                state="REQUESTED",
                input_hash=approval.candidate_payload_sha256,
                idempotency_key=(
                    f"{run.id}:provenance-finalize:{approval.candidate_payload_sha256}:"
                    f"{approval.id}:attempt-{attempt}"
                ),
                attempt_count=attempt,
                required=True,
                started_at=_now(),
            )
            session.add(step)
            request = ProvenanceFinalizeRequestedData(
                run_id=run.id,
                step_id=step.id,
                idempotency_key=step.idempotency_key,
                candidate_manifest=ArtifactRef.model_validate(run.candidate_manifest),
                candidate_payload_sha256=approval.candidate_payload_sha256,
                approval=ApprovalData(
                    approval_id=approval.id,
                    decision="approved",
                    reviewer_id=approval.reviewer_id,
                    candidate_payload_sha256=approval.candidate_payload_sha256,
                    decided_at=approval.decided_at,
                ),
            )
            self._emit(
                session,
                EventType.PROVENANCE_FINALIZE_REQUESTED,
                run,
                request,
                causation_id=causation_id,
                traceparent=None,
            )
        elif target is RunState.PUBLISHING:
            await self._create_publication_command(
                session, run, causation_id=causation_id, traceparent=None
            )
        else:
            raise WorkflowError("INVALID_STATE", f"Unsupported retry target from {prior_stage}.")

    async def _latest_step(
        self, session: AsyncSession, run_id: str, step_type: str
    ) -> RunStep | None:
        return cast(
            RunStep | None,
            await session.scalar(
                select(RunStep)
                .where(RunStep.run_id == run_id, RunStep.step_type == step_type)
                .order_by(RunStep.attempt_count.desc())
                .limit(1)
            ),
        )

    async def reconcile_stuck_runs(self, *, older_than_seconds: int = 300) -> list[str]:
        threshold = _now() - timedelta(seconds=older_than_seconds)
        async with self.session_factory() as session:
            return list(
                (
                    await session.scalars(
                        select(Run.id).where(
                            Run.updated_at < threshold,
                            Run.state.not_in(
                                [
                                    RunState.PUBLISHED.value,
                                    RunState.REJECTED.value,
                                    RunState.CANCELLED.value,
                                    RunState.FAILED.value,
                                ]
                            ),
                        )
                    )
                ).all()
            )

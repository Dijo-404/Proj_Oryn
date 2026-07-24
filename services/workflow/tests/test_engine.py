from datetime import UTC, datetime
from typing import Any

import pytest
from oryn_contracts import EventType, MessageEnvelope, RunView
from oryn_contracts.events import (
    AssemblyCompletedData,
    GenerationCompletedData,
    MediaValidation,
    NotificationCompletedData,
    ProvenanceFinalizedData,
    ProvenancePreparedData,
    PublicationCompletedData,
    ReleaseDetectedData,
    RetentionResult,
)
from oryn_contracts.values import ArtifactRef, ProviderAttempt
from oryn_platform.ids import new_ulid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from oryn_workflow.domain.exceptions import WorkflowError
from oryn_workflow.domain.policies import WorkflowPolicy
from oryn_workflow.persistence import Base, OutboxEvent, Run
from oryn_workflow.services import WorkflowEngine

PROJECT_ID = "01900000-0000-7000-8000-000000000000"
REVIEWER_ID = "01900000-0000-7000-8000-000000000040"
HASH_A = "a" * 64
HASH_B = "b" * 64


@pytest.fixture
async def context() -> tuple[async_sessionmaker[AsyncSession], WorkflowEngine]:
    database = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with database.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(database, expire_on_commit=False)
    policy = WorkflowPolicy(
        version="demo-v1",
        maximum_cost_microusd=500_000,
        maximum_runtime_seconds=900,
        estimated_costs={
            "script": 20_000,
            "image": 120_000,
            "voice": 60_000,
            "score": 30_000,
            "video": 500_000,
        },
        score_enabled=False,
        video_enabled=False,
        source_commit="0" * 40,
    )
    yield sessions, WorkflowEngine(sessions, policy)
    await database.dispose()


def message(event_type: EventType, data: Any, *, source: str) -> MessageEnvelope:
    run_id = getattr(data, "run_id", None)
    return MessageEnvelope(
        id=new_ulid(),
        type=event_type.value,
        source=source,
        subject=f"run/{run_id}" if run_id else "delivery/github-delivery",
        time=datetime.now(UTC),
        correlation_id=run_id or "github-delivery",
        causation_id=new_ulid(),
        traceparent=None,
        data=data.model_dump(mode="json"),
    )


def artifact(kind: str, suffix: str) -> ArtifactRef:
    media_types = {
        "storyboard": "application/json",
        "genblaze_manifest": "application/json",
        "hero_image": "image/png",
        "narration_audio": "audio/mpeg",
        "release_video": "video/mp4",
        "manifest_candidate": "application/json",
        "signed_manifest": "application/json",
        "detached_signature": "application/octet-stream",
        "publication_marker": "application/json",
    }
    return ArtifactRef(
        artifact_id=new_ulid(),
        kind=kind,
        uri=f"b2://oryn-drafts-dev/runs/test/{suffix}",
        sha256=(suffix[0].encode().hex() * 64)[:64],
        media_type=media_types[kind],
        size_bytes=42,
    )


def attempt() -> ProviderAttempt:
    return ProviderAttempt(
        sequence=1,
        provider="fake",
        model="deterministic-v1",
        status="succeeded",
        latency_ms=1,
        estimated_cost_microusd=1,
        actual_cost_microusd=1,
    )


async def latest_outbox(
    sessions: async_sessionmaker[AsyncSession], event_type: EventType
) -> OutboxEvent:
    async with sessions() as session:
        row = await session.scalar(
            select(OutboxEvent)
            .where(OutboxEvent.event_type == event_type.value)
            .order_by(OutboxEvent.created_at.desc(), OutboxEvent.event_id.desc())
            .limit(1)
        )
        assert row is not None
        return row


async def current_run(sessions: async_sessionmaker[AsyncSession]) -> Run:
    async with sessions() as session:
        run = await session.scalar(select(Run))
        assert run is not None
        return run


async def complete_generation(
    sessions: async_sessionmaker[AsyncSession],
    engine: WorkflowEngine,
    event_type: EventType,
    command_type: EventType,
    kind: str,
    suffix: str,
    modality: str,
) -> None:
    command = (await latest_outbox(sessions, command_type)).payload["data"]
    result = GenerationCompletedData(
        run_id=command["run_id"],
        step_id=command["step_id"],
        modality=modality,
        idempotency_key=command["idempotency_key"],
        input_hash=command["input_hash"],
        artifact=artifact(kind, suffix),
        genblaze_manifest=artifact("genblaze_manifest", f"{suffix}.manifest"),
        provider_attempts=[attempt()],
        actual_cost_microusd=1,
        completed_at=datetime.now(UTC),
    )
    await engine.handle(message(event_type, result, source="generation-service"), result)


async def test_release_to_publication_walking_skeleton(
    context: tuple[async_sessionmaker[AsyncSession], WorkflowEngine],
) -> None:
    sessions, engine = context
    release = ReleaseDetectedData(
        project_id=PROJECT_ID,
        delivery_id="github-delivery",
        github_repository_id=1,
        repository_full_name="owner/repository",
        github_release_id=2,
        tag_name="v1.0.0",
        commit_sha="1" * 40,
        release_url="https://github.com/owner/repository/releases/tag/v1.0.0",
        source_snapshot={"title": "Release", "body": "Notes"},
        source_snapshot_uri="b2://oryn-drafts-dev/ingress/github-delivery/release.json",
        source_snapshot_sha256=HASH_A,
        published_at="2026-07-23T10:15:30.123Z",
    )
    release_message = message(EventType.RELEASE_DETECTED, release, source="edge-service")
    await engine.handle(release_message, release)
    await engine.handle(release_message, release)
    assert (await current_run(sessions)).state == "SCRIPTING"

    await complete_generation(
        sessions,
        engine,
        EventType.GENERATION_SCRIPT_COMPLETED,
        EventType.GENERATION_SCRIPT_REQUESTED,
        "storyboard",
        "storyboard.json",
        "script",
    )
    assert (await current_run(sessions)).state == "GENERATING"
    await complete_generation(
        sessions,
        engine,
        EventType.GENERATION_IMAGE_COMPLETED,
        EventType.GENERATION_IMAGE_REQUESTED,
        "hero_image",
        "hero.png",
        "image",
    )
    assert (await current_run(sessions)).state == "GENERATING"
    await complete_generation(
        sessions,
        engine,
        EventType.GENERATION_VOICE_COMPLETED,
        EventType.GENERATION_VOICE_REQUESTED,
        "narration_audio",
        "narration.mp3",
        "voice",
    )
    assert (await current_run(sessions)).state == "ASSEMBLING"

    assembly_command = (await latest_outbox(sessions, EventType.ASSEMBLY_REQUESTED)).payload["data"]
    assembly = AssemblyCompletedData(
        run_id=assembly_command["run_id"],
        step_id=assembly_command["step_id"],
        idempotency_key=assembly_command["idempotency_key"],
        input_set_hash=assembly_command["input_set_hash"],
        release_video=artifact("release_video", "release.mp4"),
        audio_changelog=None,
        ffmpeg_version="7.1",
        filter_graph_sha256=HASH_B,
        validation=MediaValidation(
            valid=True,
            duration_ms=1000,
            width=1280,
            height=720,
            video_codec="h264",
            audio_codec="aac",
        ),
        completed_at=datetime.now(UTC),
    )
    await engine.handle(
        message(EventType.ASSEMBLY_COMPLETED, assembly, source="assembly-service"),
        assembly,
    )
    assert (await current_run(sessions)).state == "PROVENANCE_PREPARING"

    prepare = (await latest_outbox(sessions, EventType.PROVENANCE_PREPARE_REQUESTED)).payload[
        "data"
    ]
    candidate = artifact("manifest_candidate", "manifest.candidate.json")
    prepared = ProvenancePreparedData(
        run_id=prepare["run_id"],
        step_id=prepare["step_id"],
        idempotency_key=prepare["idempotency_key"],
        candidate_manifest=candidate,
        candidate_payload_sha256=HASH_A,
        verified_artifact_count=6,
        prepared_at=datetime.now(UTC),
    )
    await engine.handle(
        message(EventType.PROVENANCE_PREPARED, prepared, source="provenance-service"),
        prepared,
    )
    awaiting = await current_run(sessions)
    assert awaiting.state == "AWAITING_APPROVAL"

    approved = await engine.decide(
        awaiting.id,
        decision="approved",
        reviewer_id=REVIEWER_ID,
        state_version=awaiting.state_version,
        candidate_payload_sha256=HASH_A,
        idempotency_key="approval-key",
    )
    assert approved["state"] == "PROVENANCE_SIGNING"
    repeat = await engine.decide(
        awaiting.id,
        decision="approved",
        reviewer_id=REVIEWER_ID,
        state_version=awaiting.state_version,
        candidate_payload_sha256=HASH_A,
        idempotency_key="approval-key",
    )
    assert repeat["state"] == "PROVENANCE_SIGNING"
    RunView.model_validate(repeat)

    finalize = (await latest_outbox(sessions, EventType.PROVENANCE_FINALIZE_REQUESTED)).payload[
        "data"
    ]
    finalized = ProvenanceFinalizedData(
        run_id=finalize["run_id"],
        step_id=finalize["step_id"],
        idempotency_key=finalize["idempotency_key"],
        manifest_id=new_ulid(),
        signed_manifest=artifact("signed_manifest", "manifest.json"),
        detached_signature=artifact("detached_signature", "manifest.sig"),
        final_payload_sha256=HASH_B,
        key_id="oryn-demo-2026-01",
        signature_algorithm="Ed25519",
        finalized_at=datetime.now(UTC),
    )
    await engine.handle(
        message(EventType.PROVENANCE_FINALIZED, finalized, source="provenance-service"),
        finalized,
    )
    publishing = await current_run(sessions)
    assert publishing.state == "PUBLISHING"

    publication = (await latest_outbox(sessions, EventType.PUBLICATION_REQUESTED)).payload["data"]
    marker = artifact("publication_marker", "marker.json")
    completed = PublicationCompletedData(
        run_id=publication["run_id"],
        publication_id=publication["publication_id"],
        idempotency_key=publication["idempotency_key"],
        published_prefix=(
            f"b2://oryn-published-dev/projects/{PROJECT_ID}/releases/v1/"
            f"{publication['publication_id']}/"
        ),
        published_objects=[],
        publication_marker=marker,
        retention=RetentionResult(
            mode="compliance",
            retain_until="2026-07-25T10:15:30.123Z",
            verified=True,
        ),
        completed_at=datetime.now(UTC),
    )
    await engine.handle(
        message(EventType.PUBLICATION_COMPLETED, completed, source="delivery-service"),
        completed,
    )
    published = await current_run(sessions)
    assert published.state == "PUBLISHED"

    notification = NotificationCompletedData(
        run_id=published.id,
        publication_id=published.publication_id,
        channel="slack",
        destination_hash=HASH_A,
        delivery_attempt=1,
        completed_at=datetime.now(UTC),
    )
    await engine.handle(
        message(EventType.NOTIFICATION_COMPLETED, notification, source="delivery-service"),
        notification,
    )
    assert (await current_run(sessions)).state == "PUBLISHED"
    async with sessions() as session:
        assert len((await session.scalars(select(Run))).all()) == 1


async def test_stale_decision_is_rejected(
    context: tuple[async_sessionmaker[AsyncSession], WorkflowEngine],
) -> None:
    sessions, engine = context
    async with sessions() as session, session.begin():
        run = Run(
            id=new_ulid(),
            project_id=PROJECT_ID,
            repository_full_name="owner/repository",
            github_release_id=2,
            tag_name="v1",
            commit_sha="1" * 40,
            source_snapshot={},
            source_snapshot_uri="b2://draft/source.json",
            source_snapshot_sha256=HASH_A,
            state="AWAITING_APPROVAL",
            state_version=7,
            policy_version="demo-v1",
            estimated_cost_microusd=0,
            actual_cost_microusd=0,
            deadline_at=datetime.now(UTC),
            artifacts=[artifact("manifest_candidate", "candidate.json").model_dump(mode="json")],
            genblaze_manifests=[],
            candidate_manifest=artifact("manifest_candidate", "other-candidate.json").model_dump(
                mode="json"
            ),
            candidate_payload_sha256=HASH_A,
        )
        session.add(run)
    with pytest.raises(WorkflowError, match="changed"):
        await engine.decide(
            run.id,
            decision="approved",
            reviewer_id=REVIEWER_ID,
            state_version=6,
            candidate_payload_sha256=HASH_A,
            idempotency_key="stale-key",
        )

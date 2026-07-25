from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from oryn_contracts.envelope import MessageEnvelope
from oryn_contracts.events import EventType, ReleaseDetectedData
from oryn_contracts.states import RunState, can_transition
from oryn_contracts.validation import validate_message
from oryn_contracts.values import ArtifactRef

RUN_ID = "01900000-0000-7000-8000-000000000000"
ARTIFACT_ID = "01900000-0000-7000-8000-000000000010"
HASH = "a" * 64


def artifact() -> dict[str, object]:
    return {
        "artifact_id": ARTIFACT_ID,
        "kind": "release_video",
        "uri": "b2://oryn-drafts-dev/runs/0190/assembly/release.mp4",
        "sha256": HASH,
        "media_type": "video/mp4",
        "size_bytes": 42,
        "duration_ms": 1000,
        "width": 1280,
        "height": 720,
    }


def release_data() -> dict[str, object]:
    return {
        "project_id": RUN_ID,
        "delivery_id": "github-delivery-guid",
        "github_repository_id": 123456,
        "repository_full_name": "owner/repository",
        "github_release_id": 234567,
        "tag_name": "v1.2.3",
        "commit_sha": "1" * 40,
        "release_url": "https://github.com/owner/repository/releases/tag/v1.2.3",
        "source_snapshot": {"body": "Release notes"},
        "source_snapshot_uri": "b2://oryn-drafts-dev/ingress/delivery/release.json",
        "source_snapshot_sha256": HASH,
        "published_at": "2026-07-23T10:15:30.123Z",
    }


def test_documented_release_envelope_round_trips() -> None:
    value = {
        "specversion": "1.0",
        "id": "01J00000000000000000000000",
        "type": EventType.RELEASE_DETECTED,
        "source": "edge-service",
        "subject": "delivery/github-delivery-guid",
        "time": "2026-07-23T10:15:30.123Z",
        "datacontenttype": "application/json",
        "correlation_id": "github-delivery-guid",
        "causation_id": None,
        "traceparent": "00-00000000000000000000000000000000-0000000000000000-01",
        "attempt": 1,
        "data": release_data(),
    }
    envelope, payload = validate_message(value)
    assert isinstance(payload, ReleaseDetectedData)
    reparsed = MessageEnvelope.model_validate_json(envelope.model_dump_json())
    assert reparsed.id == envelope.id


def test_contracts_reject_unknown_fields_and_invalid_values() -> None:
    value = artifact()
    value["secret"] = "must not cross service boundary"
    with pytest.raises(ValidationError):
        ArtifactRef.model_validate(value)
    value = artifact()
    value["sha256"] = "SHA256:not-valid"
    with pytest.raises(ValidationError):
        ArtifactRef.model_validate(value)
    value = artifact()
    value["uri"] = "https://example.com/file.mp4"
    with pytest.raises(ValidationError):
        ArtifactRef.model_validate(value)


def test_utc_requires_z_suffix() -> None:
    data = release_data()
    data["published_at"] = datetime.now(UTC).isoformat()
    with pytest.raises(ValidationError):
        ReleaseDetectedData.model_validate(data)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (RunState.RECEIVED, RunState.SCRIPTING),
        (RunState.SCRIPTING, RunState.GENERATING),
        (RunState.GENERATING, RunState.ASSEMBLING),
        (RunState.ASSEMBLING, RunState.PROVENANCE_PREPARING),
        (RunState.PROVENANCE_PREPARING, RunState.AWAITING_APPROVAL),
        (RunState.AWAITING_APPROVAL, RunState.PROVENANCE_SIGNING),
        (RunState.PROVENANCE_SIGNING, RunState.PUBLISHING),
        (RunState.PUBLISHING, RunState.PUBLISHED),
        (RunState.AWAITING_APPROVAL, RunState.REJECTED),
        (RunState.GENERATING, RunState.FAILED),
        (RunState.GENERATING, RunState.CANCELLED),
    ],
)
def test_legal_transitions(current: RunState, target: RunState) -> None:
    assert can_transition(current, target)


@pytest.mark.parametrize("terminal", [RunState.PUBLISHED, RunState.REJECTED, RunState.CANCELLED])
def test_terminal_states_never_transition(terminal: RunState) -> None:
    assert all(not can_transition(terminal, target) for target in RunState)

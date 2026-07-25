import base64
import hashlib

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from oryn_provenance.consumers import ProvenanceProcessor
from oryn_provenance.domain.canonical import canonicalize_json, strict_json_loads
from oryn_provenance.domain.signing import SigningKey
from oryn_provenance.storage import InMemoryDraftStorage
from oryn_provenance.verification import VerificationStatus, verify_manifest


@pytest.fixture
def processor():
    store = InMemoryDraftStorage()
    asset = b"fixture video bytes"
    store.put("runs/run-1/assembly/release.mp4", asset, "video/mp4")
    seed = Ed25519PrivateKey.generate().private_bytes_raw()
    key = SigningKey.from_secret("fixture-only-key", base64.b64encode(seed).decode())
    return store, ProvenanceProcessor(store, key), key


def command() -> dict:
    return {
        "run_id": "run-1",
        "step_id": "prepare-1",
        "idempotency_key": "prepare-1",
        "source_snapshot": {
            "repository_full_name": "oryn/demo",
            "commit_sha": "a" * 40,
            "published_at": "2026-07-25T00:00:00Z",
        },
        "pipeline": {"name": "oryn", "version": "demo-v1", "source_commit": "a" * 40},
        "artifacts": [
            {
                "id": "video",
                "kind": "release_video",
                "uri": "runs/run-1/assembly/release.mp4",
                "sha256": hashlib.sha256(b"fixture video bytes").hexdigest(),
            }
        ],
        "genblaze_manifests": [],
        "artifact_set_hash": "a" * 64,
    }


def test_prepare_finalize_verify_and_idempotency(processor):
    store, service, key = processor
    prepared = service.prepare(command())
    assert service.prepare(command()) == prepared
    finalized = service.finalize(
        {
            "run_id": "run-1",
            "step_id": "finalize-1",
            "idempotency_key": "finalize-1",
            "candidate_manifest": prepared["candidate_manifest"],
            "candidate_payload_sha256": prepared["candidate_payload_sha256"],
            "approval": {
                "approval_id": "approval-1",
                "reviewer_id": "reviewer-1",
                "decision": "approved",
                "candidate_payload_sha256": prepared["candidate_payload_sha256"],
                "decided_at": "2026-07-25T00:01:00Z",
            },
        }
    )
    assert (
        service.finalize(
            {
                **{"run_id": "run-1", "step_id": "finalize-1", "idempotency_key": "finalize-1"},
                "candidate_manifest": prepared["candidate_manifest"],
                "candidate_payload_sha256": prepared["candidate_payload_sha256"],
                "approval": {
                    "approval_id": "different",
                    "reviewer_id": "reviewer",
                    "decision": "approved",
                    "candidate_payload_sha256": prepared["candidate_payload_sha256"],
                    "decided_at": "2026-07-25T00:01:00Z",
                },
            }
        )
        == finalized
    )
    import json

    envelope = json.loads(store.get(finalized["signed_manifest"]["uri"]))
    assert (
        verify_manifest(envelope, {key.key_id: key.public_key}, store).status
        == VerificationStatus.VALID
    )
    store.put("runs/run-1/assembly/release.mp4", b"modified", "video/mp4")
    assert (
        verify_manifest(envelope, {key.key_id: key.public_key}, store).status
        == VerificationStatus.ARTIFACT_HASH_MISMATCH
    )


def test_canonicalization_rejects_duplicate_keys():
    with pytest.raises(ValueError):
        strict_json_loads('{"same": 1, "same": 2}')
    assert canonicalize_json({"unicode": "é", "number": 1}) == canonicalize_json(
        {"number": 1, "unicode": "é"}
    )

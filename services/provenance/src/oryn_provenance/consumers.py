"""Idempotent command handlers; RabbitMQ wiring is supplied by the frozen platform package."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .domain.candidate import ArtifactHashMismatch, build_candidate, verify_artifact
from .domain.canonical import canonicalize_json
from .domain.manifest import finalize_candidate
from .domain.signing import SigningKey
from .storage import DraftStorage


@dataclass
class PreparedManifest:
    candidate: dict[str, Any]
    candidate_sha256: str
    candidate_uri: str
    prepared_at: str


class ProvenanceProcessor:
    """Transactional persistence adapter boundary represented by an in-memory fake here."""

    def __init__(self, storage: DraftStorage, signer: SigningKey) -> None:
        self.storage, self.signer = storage, signer
        self._prepared: dict[str, PreparedManifest] = {}
        self._finalized: dict[str, dict[str, Any]] = {}

    def prepare(self, command: dict[str, Any]) -> dict[str, Any]:
        key = command["idempotency_key"]
        existing = self._prepared.get(key)
        if existing:
            return self._prepared_event(command, existing)
        candidate, digest = build_candidate(command, self.storage)
        uri = f"runs/{command['run_id']}/provenance/manifest.candidate.json"
        # Persist the exact review bytes, not a pretty-printed reconstruction.
        bytes_to_store = canonicalize_json(candidate)
        self.storage.put(uri, bytes_to_store, "application/json")
        prepared = PreparedManifest(candidate, digest, uri, datetime.now(timezone.utc).isoformat())
        self._prepared[key] = prepared
        return self._prepared_event(command, prepared)

    def finalize(self, command: dict[str, Any]) -> dict[str, Any]:
        key = command["idempotency_key"]
        if key in self._finalized:
            return self._finalized[key]
        raw = self.storage.get(command["candidate_manifest"]["uri"])
        candidate = json.loads(raw)
        candidate_hash = hashlib.sha256(canonicalize_json(candidate)).hexdigest()
        if candidate_hash != command["candidate_payload_sha256"]:
            raise ArtifactHashMismatch("candidate manifest hash mismatch")
        for artifact in candidate.get("artifacts", []):
            verify_artifact(self.storage, artifact)
        envelope, signature = finalize_candidate(
            candidate, candidate_hash, command["approval"], self.signer
        )
        run_id = command["run_id"]
        manifest_uri = f"runs/{run_id}/provenance/manifest.json"
        signature_uri = f"runs/{run_id}/provenance/manifest.sig"
        self.storage.put(manifest_uri, canonicalize_json(envelope), "application/json")
        self.storage.put(signature_uri, signature, "application/octet-stream")
        event = {
            "type": "oryn.provenance.finalized.v1",
            "run_id": run_id,
            "step_id": command["step_id"],
            "idempotency_key": key,
            "manifest_id": command["approval"]["approval_id"],
            "signed_manifest": {
                "uri": manifest_uri,
                "sha256": hashlib.sha256(canonicalize_json(envelope)).hexdigest(),
            },
            "detached_signature": {
                "uri": signature_uri,
                "sha256": hashlib.sha256(signature).hexdigest(),
            },
            "final_payload_sha256": envelope["proof"]["payload_sha256"],
            "key_id": self.signer.key_id,
            "signature_algorithm": "Ed25519",
            "finalized_at": datetime.now(timezone.utc).isoformat(),
        }
        self._finalized[key] = event
        return event

    @staticmethod
    def _prepared_event(command: dict[str, Any], prepared: PreparedManifest) -> dict[str, Any]:
        encoded = canonicalize_json(prepared.candidate)
        return {
            "type": "oryn.provenance.prepared.v1",
            "run_id": command["run_id"],
            "step_id": command["step_id"],
            "idempotency_key": command["idempotency_key"],
            "candidate_manifest": {
                "uri": prepared.candidate_uri,
                "sha256": hashlib.sha256(encoded).hexdigest(),
                "kind": "manifest_candidate",
            },
            "candidate_payload_sha256": prepared.candidate_sha256,
            "verified_artifact_count": len(prepared.candidate["artifacts"]),
            "prepared_at": prepared.prepared_at,
        }

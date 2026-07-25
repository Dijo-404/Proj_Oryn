from __future__ import annotations

import hashlib
from copy import deepcopy
from datetime import datetime
from typing import Any

from ..storage import DraftStorage
from .canonical import canonicalize_json


class ArtifactHashMismatch(ValueError):
    pass


def _require_aware_timestamp(value: str) -> None:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps in a signed manifest must be timezone-aware")


def verify_artifact(storage: DraftStorage, artifact: dict[str, Any]) -> dict[str, Any]:
    uri = artifact.get("uri")
    expected = artifact.get("sha256")
    if not isinstance(uri, str) or not isinstance(expected, str):
        raise ArtifactHashMismatch("artifact must include uri and sha256")
    actual = hashlib.sha256(storage.get(uri)).hexdigest()
    if actual != expected:
        raise ArtifactHashMismatch(f"hash mismatch for {uri}")
    copied = deepcopy(artifact)
    copied["size_bytes"] = len(storage.get(uri))
    return copied


def build_candidate(command: dict[str, Any], storage: DraftStorage) -> tuple[dict[str, Any], str]:
    """Construct a deterministic, approval-free candidate from verified inputs."""
    source = deepcopy(command["source_snapshot"])
    pipeline = deepcopy(command["pipeline"])
    if source.get("commit_sha") != pipeline.get("source_commit"):
        raise ValueError("source and pipeline commit SHA differ")
    if "published_at" in source:
        _require_aware_timestamp(source["published_at"])
    artifacts = [verify_artifact(storage, item) for item in command.get("artifacts", [])]
    manifests = [verify_artifact(storage, item) for item in command.get("genblaze_manifests", [])]
    artifacts.sort(
        key=lambda item: (str(item.get("kind", "")), str(item.get("id", "")), item["uri"])
    )
    manifests.sort(key=lambda item: (str(item.get("id", "")), item["uri"]))
    payload = {
        "schema": "oryn.manifest.v1",
        "run_id": command["run_id"],
        "source": source,
        "pipeline": pipeline,
        "artifacts": artifacts,
        "genblaze_manifests": manifests,
    }
    digest = hashlib.sha256(canonicalize_json(payload)).hexdigest()
    return payload, digest

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Mapping

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .domain.canonical import CanonicalizationError, canonicalize_json
from .domain.signing import verify
from .storage import DraftStorage


class VerificationStatus(StrEnum):
    VALID = "VALID"
    INVALID_SCHEMA = "INVALID_SCHEMA"
    UNKNOWN_KEY = "UNKNOWN_KEY"
    INVALID_SIGNATURE = "INVALID_SIGNATURE"
    ARTIFACT_HASH_MISMATCH = "ARTIFACT_HASH_MISMATCH"
    ARTIFACT_UNAVAILABLE = "ARTIFACT_UNAVAILABLE"
    INVALID_APPROVAL = "INVALID_APPROVAL"


@dataclass(frozen=True)
class VerificationResult:
    status: VerificationStatus
    checks: dict[str, str]


def verify_manifest(
    envelope: Mapping[str, Any],
    trusted_keys: Mapping[str, Ed25519PublicKey],
    storage: DraftStorage | None = None,
) -> VerificationResult:
    try:
        payload, proof = envelope["payload"], envelope["proof"]
        key_id = proof["key_id"]
        signature = base64.b64decode(proof["signature"], validate=True)
        canonical = canonicalize_json(payload)
    except (KeyError, TypeError, ValueError, CanonicalizationError):
        return VerificationResult(VerificationStatus.INVALID_SCHEMA, {"schema": "invalid"})
    if key_id not in trusted_keys:
        return VerificationResult(VerificationStatus.UNKNOWN_KEY, {"key": "unknown"})
    if proof.get("payload_sha256") != hashlib.sha256(canonical).hexdigest():
        return VerificationResult(VerificationStatus.INVALID_SIGNATURE, {"digest": "mismatch"})
    if not verify(trusted_keys[key_id], canonical, signature):
        return VerificationResult(VerificationStatus.INVALID_SIGNATURE, {"signature": "invalid"})
    approval = payload.get("approval")
    if approval is not None and approval.get("decision") != "approved":
        return VerificationResult(VerificationStatus.INVALID_APPROVAL, {"approval": "not approved"})
    checks = {"schema": "valid", "signature": "valid"}
    if storage is not None:
        for artifact in payload.get("artifacts", []):
            try:
                actual = hashlib.sha256(storage.get(artifact["uri"])).hexdigest()
            except (KeyError, OSError):
                return VerificationResult(
                    VerificationStatus.ARTIFACT_UNAVAILABLE,
                    {"artifact": artifact.get("uri", "unknown")},
                )
            if actual != artifact.get("sha256"):
                return VerificationResult(
                    VerificationStatus.ARTIFACT_HASH_MISMATCH, {"artifact": artifact["uri"]}
                )
        checks["artifacts"] = "valid"
    return VerificationResult(VerificationStatus.VALID, checks)

from __future__ import annotations

import base64
import hashlib
from copy import deepcopy
from typing import Any

from .canonical import canonicalize_json
from .signing import SigningKey, verify


class ApprovalError(ValueError):
    pass


def finalize_candidate(
    candidate: dict[str, Any], candidate_sha256: str, approval: dict[str, Any], signer: SigningKey
) -> tuple[dict[str, Any], bytes]:
    if approval.get("decision") != "approved":
        raise ApprovalError("only approved decisions may be finalized")
    if approval.get("candidate_payload_sha256") != candidate_sha256:
        raise ApprovalError("approval is bound to a different candidate")
    actual_hash = hashlib.sha256(canonicalize_json(candidate)).hexdigest()
    if actual_hash != candidate_sha256:
        raise ApprovalError("candidate object no longer matches its approved hash")
    payload = deepcopy(candidate)
    payload["approval"] = {
        field: approval[field]
        for field in (
            "approval_id",
            "reviewer_id",
            "decision",
            "candidate_payload_sha256",
            "decided_at",
        )
    }
    canonical = canonicalize_json(payload)
    signature = signer.sign(canonical)
    if not verify(signer.public_key, canonical, signature):
        raise ApprovalError("immediate signature verification failed")
    envelope = {
        "payload": payload,
        "proof": {
            "canonicalization": "rfc8785",
            "canonicalization_version": "0.1.4",
            "payload_sha256": hashlib.sha256(canonical).hexdigest(),
            "key_id": signer.key_id,
            "key_fingerprint_sha256": signer.fingerprint_sha256,
            "signature_algorithm": "Ed25519",
            "signature_encoding": "base64",
            "signature": base64.b64encode(signature).decode("ascii"),
        },
    }
    return envelope, signature

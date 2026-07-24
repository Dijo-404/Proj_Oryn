"""GitHub SHA-256 webhook signature verification over raw bytes."""

import hashlib
import hmac
import re

SIGNATURE_PATTERN = re.compile(r"^sha256=([0-9a-f]{64})$")


def sign_body(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, body: bytes, signature: str | None) -> bool:
    if signature is None or SIGNATURE_PATTERN.fullmatch(signature) is None:
        return False
    return hmac.compare_digest(sign_body(secret, body), signature)

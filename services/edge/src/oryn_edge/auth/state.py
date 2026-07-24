"""Short-lived HMAC-authenticated OAuth state cookies."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class OAuthState:
    nonce: str
    issued_at: int


class OAuthStateCodec:
    def __init__(self, secret: str, ttl_seconds: int) -> None:
        self.secret = secret.encode()
        self.ttl_seconds = ttl_seconds

    def create(self) -> tuple[str, str]:
        state = OAuthState(nonce=secrets.token_urlsafe(32), issued_at=int(time.time()))
        payload = json.dumps(
            {"nonce": state.nonce, "issued_at": state.issued_at},
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        signature = hmac.new(self.secret, encoded.encode(), hashlib.sha256).hexdigest()
        return state.nonce, f"{encoded}.{signature}"

    def verify(self, query_state: str, cookie: str | None) -> bool:
        if cookie is None or "." not in cookie:
            return False
        encoded, supplied_signature = cookie.rsplit(".", 1)
        expected = hmac.new(self.secret, encoded.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, supplied_signature):
            return False
        try:
            padding = "=" * (-len(encoded) % 4)
            value = json.loads(base64.urlsafe_b64decode(encoded + padding))
            nonce = str(value["nonce"])
            issued_at = int(value["issued_at"])
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return False
        age = int(time.time()) - issued_at
        return hmac.compare_digest(nonce, query_state) and 0 <= age <= self.ttl_seconds

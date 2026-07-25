from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


class SigningError(ValueError):
    pass


@dataclass(frozen=True)
class SigningKey:
    key_id: str
    private_key: Ed25519PrivateKey

    @classmethod
    def from_secret(cls, key_id: str, secret: str) -> "SigningKey":
        """Load a PEM private key or an unpadded/base64 encoded 32-byte seed."""
        try:
            if "BEGIN" in secret:
                key = serialization.load_pem_private_key(secret.encode(), password=None)
                if not isinstance(key, Ed25519PrivateKey):
                    raise SigningError("configured key is not Ed25519")
            else:
                raw = base64.b64decode(secret + "=" * (-len(secret) % 4), validate=True)
                key = Ed25519PrivateKey.from_private_bytes(raw)
        except (ValueError, TypeError) as exc:
            raise SigningError("invalid Ed25519 private key") from exc
        return cls(key_id=key_id, private_key=key)

    @property
    def public_key(self) -> Ed25519PublicKey:
        return self.private_key.public_key()

    @property
    def fingerprint_sha256(self) -> str:
        return hashlib.sha256(self.public_bytes()).hexdigest()

    def public_bytes(self) -> bytes:
        return self.public_key.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def public_pem(self) -> str:
        return self.public_key.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode("ascii")

    def sign(self, payload: bytes) -> bytes:
        return self.private_key.sign(payload)


def verify(public_key: Ed25519PublicKey, payload: bytes, signature: bytes) -> bool:
    try:
        public_key.verify(signature, payload)
    except Exception:  # InvalidSignature intentionally maps to a safe boolean boundary.
        return False
    return True


def public_key_from_base64(value: str) -> Ed25519PublicKey:
    raw = base64.b64decode(value, validate=True)
    return Ed25519PublicKey.from_public_bytes(raw)

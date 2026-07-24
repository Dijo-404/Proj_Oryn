"""Small dependency-free ULID generator for cross-service identifiers."""

import secrets
import time

_ENCODING = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _encode(value: int, length: int) -> str:
    chars = ["0"] * length
    for index in range(length - 1, -1, -1):
        chars[index] = _ENCODING[value & 31]
        value >>= 5
    return "".join(chars)


def new_ulid(*, timestamp_ms: int | None = None) -> str:
    """Return a lexicographically sortable 26-character ULID."""

    milliseconds = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    if not 0 <= milliseconds < 2**48:
        raise ValueError("ULID timestamp is outside the 48-bit range")
    return _encode(milliseconds, 10) + _encode(secrets.randbits(80), 16)

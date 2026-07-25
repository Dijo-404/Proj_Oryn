"""Minimal W3C traceparent creation/propagation."""

import re
import secrets

TRACEPARENT = re.compile(
    r"^(?P<version>[0-9a-f]{2})-(?P<trace>[0-9a-f]{32})-[0-9a-f]{16}-(?P<flags>[0-9a-f]{2})$"
)


def new_traceparent() -> str:
    return f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01"


def child_traceparent(parent: str | None) -> str:
    if parent is None:
        return new_traceparent()
    match = TRACEPARENT.fullmatch(parent)
    if match is None or set(match.group("trace")) == {"0"}:
        return new_traceparent()
    version = match.group("version")
    trace_id = match.group("trace")
    flags = match.group("flags")
    return f"{version}-{trace_id}-{secrets.token_hex(8)}-{flags}"

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class ObjectHead:
    uri: str
    sha256: str
    size: int
    content_type: str | None = None
    retain_until: datetime | None = None
    retention_mode: str | None = None


class DraftStorage(Protocol):
    def get(self, uri: str) -> bytes: ...
    def put(self, uri: str, content: bytes, content_type: str) -> ObjectHead: ...
    def head(self, uri: str) -> ObjectHead: ...


class InMemoryDraftStorage:
    """Test fake; production adapters must stream B2 responses to the hasher."""

    def __init__(self) -> None:
        self._objects: dict[str, tuple[bytes, str]] = {}

    def get(self, uri: str) -> bytes:
        return self._objects[uri][0]

    def put(
        self, uri: str, content: bytes, content_type: str = "application/octet-stream"
    ) -> ObjectHead:
        self._objects[uri] = (content, content_type)
        return self.head(uri)

    def head(self, uri: str) -> ObjectHead:
        content, content_type = self._objects[uri]
        return ObjectHead(uri, hashlib.sha256(content).hexdigest(), len(content), content_type)

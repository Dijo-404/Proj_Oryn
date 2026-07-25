from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class ExistingObjectMismatch(ValueError):
    pass


@dataclass(frozen=True)
class PublishedObject:
    key: str
    sha256: str
    size: int
    content_type: str
    retention_mode: str
    retain_until: datetime


class PublishedStorage(Protocol):
    def get(self, key: str) -> bytes: ...
    def head(self, key: str) -> PublishedObject: ...
    def put_immutable(
        self,
        key: str,
        content: bytes,
        content_type: str,
        retention_mode: str,
        retain_until: datetime,
    ) -> PublishedObject: ...


class InMemoryPublishedStorage:
    def __init__(self) -> None:
        self._objects: dict[str, PublishedObject] = {}
        self._contents: dict[str, bytes] = {}

    def get(self, key: str) -> bytes:
        return self._contents[key]

    def head(self, key: str) -> PublishedObject:
        return self._objects[key]

    def put_immutable(
        self,
        key: str,
        content: bytes,
        content_type: str,
        retention_mode: str,
        retain_until: datetime,
    ) -> PublishedObject:
        proposed = PublishedObject(
            key,
            hashlib.sha256(content).hexdigest(),
            len(content),
            content_type,
            retention_mode,
            retain_until,
        )
        existing = self._objects.get(key)
        if existing and existing != proposed:
            raise ExistingObjectMismatch(
                f"published object already exists with different hash or retention: {key}"
            )
        self._objects[key] = proposed
        self._contents[key] = content
        return proposed

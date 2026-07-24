"""Narrow source-snapshot and artifact-download adapter boundaries."""

import asyncio
import hashlib
from pathlib import Path
from typing import Protocol


class SnapshotStore(Protocol):
    async def put(self, delivery_id: str, body: bytes) -> str: ...


class FilesystemSnapshotStore:
    """Local/test storage that returns the same B2-shaped reference used in events."""

    def __init__(self, root: Path, bucket: str) -> None:
        self.root = root
        self.bucket = bucket

    async def put(self, delivery_id: str, body: bytes) -> str:
        safe_id = hashlib.sha256(delivery_id.encode()).hexdigest()
        path = self.root / safe_id / "release.json"

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(body)
            temporary.replace(path)

        await asyncio.to_thread(write)
        return f"b2://{self.bucket}/ingress/{delivery_id}/release.json"


class ArtifactAccess(Protocol):
    async def download_url(self, artifact_id: str) -> str: ...


class DevelopmentArtifactAccess:
    async def download_url(self, artifact_id: str) -> str:
        return f"https://downloads.invalid/v1/artifacts/{artifact_id}?expires=300"

"""
Storage abstraction for the Generation Service.

Protocol:
  put_file(key, data, sha256) -> StoredObject
  get_file(key) -> bytes
  head(key) -> ObjectMeta
  exists_with_hash(key, sha256) -> bool
  delete_temporary(key) -> None

SHA-256 is computed while streaming for B2 uploads.
Presigned URLs and credentials MUST NOT appear in events.
"""

from __future__ import annotations

import hashlib
import io
import shutil
from pathlib import Path
from typing import Protocol, runtime_checkable

import boto3
import botocore.exceptions
from dataclasses import dataclass


@dataclass(frozen=True)
class ObjectMeta:
    key: str
    size_bytes: int
    sha256: str  # 64-char lowercase hex


@dataclass(frozen=True)
class StoredObject:
    uri: str          # b2://<bucket>/<key> or file://<path>
    sha256: str       # 64-char lowercase hex
    size_bytes: int
    key: str


@runtime_checkable
class StorageBackend(Protocol):
    def put_file(self, key: str, data: bytes, expected_sha256: str | None = None) -> StoredObject:
        """Upload data. If expected_sha256 given, verify integrity."""
        ...

    def get_file(self, key: str) -> bytes:
        """Download object content."""
        ...

    def head(self, key: str) -> ObjectMeta:
        """Return metadata without downloading content. Raises KeyError if not found."""
        ...

    def exists_with_hash(self, key: str, sha256: str) -> bool:
        """Return True iff object exists and its SHA-256 matches."""
        ...

    def delete_temporary(self, key: str) -> None:
        """Delete a temporary/draft object. No-op if not found."""
        ...


# ---------------------------------------------------------------------------
# Filesystem fake (for tests)
# ---------------------------------------------------------------------------


class FilesystemStorage:
    """Filesystem-backed storage for local development and tests."""

    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Sanitize: prevent path traversal
        parts = [p for p in key.replace("\\", "/").split("/") if p and p != ".."]
        return self._root.joinpath(*parts)

    def put_file(self, key: str, data: bytes, expected_sha256: str | None = None) -> StoredObject:
        sha256 = _compute_sha256(data)
        if expected_sha256 and sha256 != expected_sha256.lower():
            raise IntegrityError(f"SHA-256 mismatch on upload: key={key}")
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        uri = f"file://{dest.as_posix()}"
        return StoredObject(uri=uri, sha256=sha256, size_bytes=len(data), key=key)

    def get_file(self, key: str) -> bytes:
        p = self._path(key)
        if not p.exists():
            raise KeyError(f"Object not found: {key}")
        return p.read_bytes()

    def head(self, key: str) -> ObjectMeta:
        p = self._path(key)
        if not p.exists():
            raise KeyError(f"Object not found: {key}")
        data = p.read_bytes()
        return ObjectMeta(key=key, size_bytes=len(data), sha256=_compute_sha256(data))

    def exists_with_hash(self, key: str, sha256: str) -> bool:
        try:
            meta = self.head(key)
            return meta.sha256 == sha256.lower()
        except KeyError:
            return False

    def delete_temporary(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()


# ---------------------------------------------------------------------------
# B2/S3-compatible storage (production)
# ---------------------------------------------------------------------------


class B2Storage:
    """
    B2/S3-compatible draft storage adapter.

    Objects are private. Presigned URLs and credentials never enter events.
    Idempotency: existing object with same key and matching hash is reused.
    Existing object with different hash raises IntegrityError.
    """

    def __init__(
        self,
        bucket: str,
        key_id: str,
        app_key: str,
        region: str,
        endpoint_url: str | None = None,
    ) -> None:
        self._bucket = bucket
        session = boto3.Session(
            aws_access_key_id=key_id,
            aws_secret_access_key=app_key,
            region_name=region,
        )
        kwargs: dict = {"service_name": "s3"}
        if endpoint_url:
            kwargs["endpoint_url"] = endpoint_url
        self._s3 = session.client(**kwargs)

    def put_file(self, key: str, data: bytes, expected_sha256: str | None = None) -> StoredObject:
        sha256 = _compute_sha256(data)
        if expected_sha256 and sha256 != expected_sha256.lower():
            raise IntegrityError(f"SHA-256 mismatch before upload: key={key}")

        # Idempotency check
        try:
            existing = self.head(key)
            if existing.sha256 == sha256:
                # Same content — reuse
                uri = f"b2://{self._bucket}/{key}"
                return StoredObject(uri=uri, sha256=sha256, size_bytes=existing.size_bytes, key=key)
            else:
                raise IntegrityError(
                    f"Existing object has different hash: key={key}. "
                    "Cannot overwrite with different content."
                )
        except KeyError:
            pass  # object doesn't exist, proceed with upload

        self._s3.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            Metadata={"sha256": sha256},
        )

        # Verify upload
        confirmed = self.head(key)
        if confirmed.sha256 != sha256:
            raise IntegrityError(f"Post-upload hash mismatch: key={key}")

        uri = f"b2://{self._bucket}/{key}"
        return StoredObject(uri=uri, sha256=sha256, size_bytes=len(data), key=key)

    def get_file(self, key: str) -> bytes:
        try:
            resp = self._s3.get_object(Bucket=self._bucket, Key=key)
            return resp["Body"].read()
        except botocore.exceptions.ClientError as e:
            if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
                raise KeyError(f"Object not found: {key}") from e
            raise

    def head(self, key: str) -> ObjectMeta:
        try:
            resp = self._s3.head_object(Bucket=self._bucket, Key=key)
            size = resp["ContentLength"]
            sha256 = resp.get("Metadata", {}).get("sha256", "")
            if not sha256:
                # Recompute from download (fallback only; should not occur in normal operation)
                data = self.get_file(key)
                sha256 = _compute_sha256(data)
                size = len(data)
            return ObjectMeta(key=key, size_bytes=size, sha256=sha256)
        except botocore.exceptions.ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey"):
                raise KeyError(f"Object not found: {key}") from e
            raise

    def exists_with_hash(self, key: str, sha256: str) -> bool:
        try:
            meta = self.head(key)
            return meta.sha256 == sha256.lower()
        except KeyError:
            return False

    def delete_temporary(self, key: str) -> None:
        try:
            self._s3.delete_object(Bucket=self._bucket, Key=key)
        except botocore.exceptions.ClientError:
            pass  # tolerate not-found


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class IntegrityError(RuntimeError):
    """Raised when storage detects a hash mismatch."""


def build_storage_backend(settings) -> StorageBackend:
    """Factory — returns filesystem (tests) or B2 (production) backend."""
    if settings.oryn_storage_backend == "filesystem":
        return FilesystemStorage(settings.oryn_storage_fs_root)
    return B2Storage(
        bucket=settings.b2_draft_bucket,
        key_id=settings.b2_key_id,
        app_key=settings.b2_app_key,
        region=settings.b2_region,
        endpoint_url=settings.b2_endpoint_url or None,
    )

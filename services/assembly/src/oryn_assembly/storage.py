"""Assembly storage — reuses the same protocol as the Generation Service."""

from __future__ import annotations

# Re-export from the generation storage module (same protocol, same B2 logic)
# The assembly service has its own pyproject.toml and doesn't import from generation.
# We duplicate the minimal implementation here to keep services independent.

import hashlib
from pathlib import Path

import boto3
import botocore.exceptions


class IntegrityError(RuntimeError):
    """Raised when storage detects a hash mismatch."""


class FilesystemStorage:
    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        parts = [p for p in key.replace("\\", "/").split("/") if p and p != ".."]
        return self._root.joinpath(*parts)

    def put_file(self, key: str, data: bytes, expected_sha256: str | None = None):
        sha256 = hashlib.sha256(data).hexdigest()
        if expected_sha256 and sha256 != expected_sha256.lower():
            raise IntegrityError(f"SHA-256 mismatch on upload: key={key}")
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        from dataclasses import dataclass

        @dataclass
        class Obj:
            uri: str
            sha256: str
            size_bytes: int
            key: str

        return Obj(uri=f"file://{dest.as_posix()}", sha256=sha256, size_bytes=len(data), key=key)

    def get_file(self, key: str) -> bytes:
        p = self._path(key)
        if not p.exists():
            # Try as absolute path (file:// URIs)
            p2 = Path(key)
            if p2.exists():
                return p2.read_bytes()
            raise KeyError(f"Object not found: {key}")
        return p.read_bytes()

    def head(self, key: str):
        p = self._path(key)
        if not p.exists():
            raise KeyError(f"Object not found: {key}")
        data = p.read_bytes()
        from dataclasses import dataclass

        @dataclass
        class Meta:
            key: str
            size_bytes: int
            sha256: str

        return Meta(key=key, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())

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


def build_storage_backend(settings):
    if settings.oryn_storage_backend == "filesystem":
        return FilesystemStorage(settings.oryn_storage_fs_root)
    # B2 — import lazily

    class _B2Storage:
        def __init__(self):
            session = boto3.Session(
                aws_access_key_id=settings.b2_key_id,
                aws_secret_access_key=settings.b2_app_key,
                region_name=settings.b2_region,
            )
            kwargs = {"service_name": "s3"}
            if settings.b2_endpoint_url:
                kwargs["endpoint_url"] = settings.b2_endpoint_url
            self._s3 = session.client(**kwargs)
            self._bucket = settings.b2_draft_bucket

        def put_file(self, key, data, expected_sha256=None):
            sha256 = hashlib.sha256(data).hexdigest()
            if expected_sha256 and sha256 != expected_sha256.lower():
                raise IntegrityError(f"SHA-256 mismatch: key={key}")
            self._s3.put_object(
                Bucket=self._bucket, Key=key, Body=data, Metadata={"sha256": sha256}
            )

            from dataclasses import dataclass

            @dataclass
            class Obj:
                uri: str
                sha256: str
                size_bytes: int
                key: str

            return Obj(
                uri=f"b2://{self._bucket}/{key}", sha256=sha256, size_bytes=len(data), key=key
            )

        def get_file(self, key):
            try:
                resp = self._s3.get_object(Bucket=self._bucket, Key=key)
                return resp["Body"].read()
            except botocore.exceptions.ClientError as e:
                if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
                    raise KeyError(f"Not found: {key}") from e
                raise

        def head(self, key):
            try:
                resp = self._s3.head_object(Bucket=self._bucket, Key=key)
                from dataclasses import dataclass

                @dataclass
                class Meta:
                    key: str
                    size_bytes: int
                    sha256: str

                return Meta(
                    key=key,
                    size_bytes=resp["ContentLength"],
                    sha256=resp.get("Metadata", {}).get("sha256", ""),
                )
            except botocore.exceptions.ClientError as e:
                if e.response["Error"]["Code"] in ("404", "NoSuchKey"):
                    raise KeyError(f"Not found: {key}") from e
                raise

        def exists_with_hash(self, key, sha256):
            try:
                meta = self.head(key)
                return meta.sha256 == sha256.lower()
            except KeyError:
                return False

        def delete_temporary(self, key):
            try:
                self._s3.delete_object(Bucket=self._bucket, Key=key)
            except Exception:
                pass

    return _B2Storage()

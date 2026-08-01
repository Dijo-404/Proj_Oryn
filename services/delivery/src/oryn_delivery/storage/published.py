from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from botocore.exceptions import ClientError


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
        if retain_until.tzinfo is None:
            raise ValueError("retain_until must be timezone-aware")
        normalized_retain_until = retain_until.astimezone(timezone.utc).replace(
            microsecond=0
        )
        proposed = PublishedObject(
            key,
            hashlib.sha256(content).hexdigest(),
            len(content),
            content_type,
            retention_mode,
            normalized_retain_until,
        )
        existing = self._objects.get(key)
        if existing and existing != proposed:
            raise ExistingObjectMismatch(
                f"published object already exists with different hash or retention: {key}"
            )
        self._objects[key] = proposed
        self._contents[key] = content
        return proposed


class B2PublishedStorage:
    """Backblaze B2 published storage with per-object Object Lock retention."""

    def __init__(
        self,
        *,
        bucket: str,
        key_id: str,
        app_key: str,
        region: str,
        endpoint_url: str | None = None,
        client: Any | None = None,
    ) -> None:
        self._bucket = bucket
        if client is not None:
            self._client = client
            return
        import boto3
        from botocore.config import Config

        self._client = boto3.client(
            "s3",
            aws_access_key_id=key_id,
            aws_secret_access_key=app_key,
            region_name=region,
            endpoint_url=endpoint_url or f"https://s3.{region}.backblazeb2.com",
            config=Config(signature_version="s3v4"),
        )

    def verify_bucket_object_lock(self) -> None:
        response = self._client.get_object_lock_configuration(Bucket=self._bucket)
        if (response.get("ObjectLockConfiguration") or {}).get(
            "ObjectLockEnabled"
        ) != "Enabled":
            raise RuntimeError(
                f"B2 bucket {self._bucket!r} does not have Object Lock enabled"
            )

    def get(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        return response["Body"].read()

    def head(self, key: str) -> PublishedObject:
        response = self._client.head_object(Bucket=self._bucket, Key=key)
        metadata = response.get("Metadata") or {}
        sha256 = metadata.get("sha256")
        if not sha256:
            sha256 = hashlib.sha256(self.get(key)).hexdigest()
        retain_until = response.get("ObjectLockRetainUntilDate")
        mode = str(response.get("ObjectLockMode") or "").lower()
        if retain_until is None or mode not in {"governance", "compliance"}:
            raise ValueError(
                f"published object is missing verified Object Lock retention: {key}"
            )
        if retain_until.tzinfo is None:
            raise ValueError(f"published object has a naive retention timestamp: {key}")
        normalized_retain_until = retain_until.astimezone(timezone.utc).replace(
            microsecond=0
        )
        return PublishedObject(
            key=key,
            sha256=sha256,
            size=int(response["ContentLength"]),
            content_type=str(response.get("ContentType") or "application/octet-stream"),
            retention_mode=mode,
            retain_until=normalized_retain_until,
        )

    def put_immutable(
        self,
        key: str,
        content: bytes,
        content_type: str,
        retention_mode: str,
        retain_until: datetime,
    ) -> PublishedObject:
        if retain_until.tzinfo is None:
            raise ValueError("retain_until must be timezone-aware")
        normalized_retain_until = retain_until.astimezone(timezone.utc).replace(
            microsecond=0
        )
        proposed = PublishedObject(
            key=key,
            sha256=hashlib.sha256(content).hexdigest(),
            size=len(content),
            content_type=content_type,
            retention_mode=retention_mode.lower(),
            retain_until=normalized_retain_until,
        )
        try:
            existing = self.head(key)
        except ClientError as exc:
            code = str((exc.response.get("Error") or {}).get("Code") or "")
            if code not in {"404", "NoSuchKey", "NotFound"}:
                raise
        else:
            if existing != proposed:
                raise ExistingObjectMismatch(
                    f"published object already exists with different hash or retention: {key}"
                )
            return existing

        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
            Metadata={"sha256": proposed.sha256},
            ObjectLockMode=retention_mode.upper(),
            ObjectLockRetainUntilDate=normalized_retain_until,
            ChecksumAlgorithm="SHA256",
        )
        confirmed = self.head(key)
        if confirmed != proposed:
            raise ValueError(f"B2 read-back hash or retention mismatch: {key}")
        return confirmed

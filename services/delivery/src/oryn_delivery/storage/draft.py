from __future__ import annotations

from typing import Any, Protocol
from urllib.parse import unquote, urlparse


class DraftStorage(Protocol):
    def get(self, uri: str) -> bytes: ...


class B2DraftStorage:
    """Read private ``b2://bucket/key`` draft references through the S3 API."""

    def __init__(
        self,
        *,
        key_id: str,
        app_key: str,
        region: str,
        endpoint_url: str | None = None,
        client: Any | None = None,
    ) -> None:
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

    def get(self, uri: str) -> bytes:
        bucket, key = parse_b2_uri(uri)
        response = self._client.get_object(Bucket=bucket, Key=key)
        return response["Body"].read()


def parse_b2_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri)
    if parsed.scheme != "b2" or not parsed.netloc or not parsed.path.lstrip("/"):
        raise ValueError("draft URI must use b2://<bucket>/<key>")
    return parsed.netloc, unquote(parsed.path.lstrip("/"))

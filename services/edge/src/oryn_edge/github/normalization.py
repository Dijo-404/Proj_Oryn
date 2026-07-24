"""Stable, bounded release snapshot construction."""

import hashlib
import json
from typing import Any


def normalized_release(
    payload: dict[str, Any],
    *,
    delivery_id: str,
    commit_sha: str,
) -> dict[str, Any]:
    release = payload["release"]
    repository = payload["repository"]
    author = release.get("author") or {}
    body = str(release.get("body") or "").replace("\r\n", "\n").replace("\r", "\n")
    title = str(release.get("name") or release["tag_name"])
    return {
        "repository_id": int(repository["id"]),
        "repository_full_name": str(repository["full_name"]),
        "release_id": int(release["id"]),
        "tag_name": str(release["tag_name"]),
        "title": title,
        "body": body,
        "author_login": str(author.get("login") or "unknown"),
        "url": str(release["html_url"]),
        "published_at": str(release["published_at"]),
        "commit_sha": commit_sha,
        "delivery_id": delivery_id,
    }


def canonical_snapshot_bytes(snapshot: dict[str, Any]) -> bytes:
    return json.dumps(
        snapshot,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()


def snapshot_sha256(snapshot: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_snapshot_bytes(snapshot)).hexdigest()

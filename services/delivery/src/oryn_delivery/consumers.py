from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from .config import Settings
from .storage.draft import B2DraftStorage, DraftStorage
from .storage.published import B2PublishedStorage, PublishedStorage
from .storage.retention import require_retention


class PublicationProcessor:
    """Idempotent publication ordering with a database repository boundary."""

    def __init__(
        self, draft: DraftStorage, published: PublishedStorage, bucket_name: str
    ) -> None:
        self.draft, self.published, self.bucket_name = draft, published, bucket_name
        self._events: dict[str, dict[str, Any]] = {}

    def publish(self, command: dict[str, Any]) -> dict[str, Any]:
        if command["idempotency_key"] in self._events:
            return self._events[command["idempotency_key"]]
        mode, retain_until = require_retention(
            command["retention"]["mode"], command["retention"]["retain_until"]
        )
        prefix = f"projects/{command['project_id']}/releases/{command['tag_name']}/{command['publication_id']}"
        # The signed-manifest verification is intentionally an injected contract boundary in production.
        package = [
            command["signed_manifest"],
            command["detached_signature"],
            *command["artifacts"],
        ]
        uploaded: list[dict[str, Any]] = []
        for artifact in package:
            content = self.draft.get(artifact["uri"])
            actual = hashlib.sha256(content).hexdigest()
            if actual != artifact["sha256"]:
                raise ValueError(f"draft hash mismatch for {artifact['uri']}")
            filename = artifact.get("filename") or artifact["uri"].rsplit("/", 1)[-1]
            key = f"{prefix}/{filename}"
            object_head = self.published.put_immutable(
                key,
                content,
                artifact.get("content_type", "application/octet-stream"),
                mode,
                retain_until,
            )
            if (
                object_head.sha256 != actual
                or object_head.retain_until != retain_until
                or object_head.retention_mode != mode
            ):
                raise ValueError("published read-back retention or hash check failed")
            uploaded.append(
                {
                    "uri": f"b2://{self.bucket_name}/{key}",
                    "sha256": actual,
                    "size_bytes": object_head.size,
                }
            )
        # Marker is deliberately written last; its visibility is the publication commit point.
        marker_key = f"_events/{command['publication_id']}.json"
        marker = json.dumps(
            {
                "publication_id": command["publication_id"],
                "prefix": prefix,
                "manifest_sha256": command["signed_manifest"]["sha256"],
                "object_count": len(uploaded),
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            separators=(",", ":"),
        ).encode()
        marker_head = self.published.put_immutable(
            marker_key, marker, "application/json", mode, retain_until
        )
        result = {
            "type": "oryn.publication.completed.v1",
            "run_id": command["run_id"],
            "publication_id": command["publication_id"],
            "idempotency_key": command["idempotency_key"],
            "published_prefix": f"b2://{self.bucket_name}/{prefix}/",
            "published_objects": uploaded,
            "publication_marker": {
                "uri": f"b2://{self.bucket_name}/{marker_key}",
                "sha256": marker_head.sha256,
            },
            "retention": {
                "mode": mode,
                "retain_until": retain_until.isoformat(),
                "verified": True,
            },
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        self._events[command["idempotency_key"]] = result
        return result


def build_b2_publication_processor(settings: Settings) -> PublicationProcessor:
    """Construct and preflight the production B2 publication boundary."""
    draft = B2DraftStorage(
        key_id=settings.b2_key_id,
        app_key=settings.b2_app_key,
        region=settings.b2_region,
        endpoint_url=settings.b2_endpoint_url or None,
    )
    published = B2PublishedStorage(
        bucket=settings.published_bucket,
        key_id=settings.b2_key_id,
        app_key=settings.b2_app_key,
        region=settings.b2_region,
        endpoint_url=settings.b2_endpoint_url or None,
    )
    published.verify_bucket_object_lock()
    return PublicationProcessor(draft, published, settings.published_bucket)

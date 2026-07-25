"""Fast, signature-first, idempotent GitHub release ingestion."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime

import structlog
from oryn_contracts import EventType, MessageEnvelope
from oryn_contracts.events import ReleaseDetectedData
from oryn_platform.ids import new_ulid
from oryn_platform.observability import child_traceparent
from oryn_platform.outbox import OutboxState
from pydantic import HttpUrl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oryn_edge.config import EdgeSettings
from oryn_edge.github.client import GitHubApiError
from oryn_edge.github.normalization import (
    canonical_snapshot_bytes,
    normalized_release,
    snapshot_sha256,
)
from oryn_edge.github.signatures import verify_signature
from oryn_edge.github.tags import GitDataClient, resolve_tag_commit
from oryn_edge.persistence import OutboxEvent, Project, WebhookDelivery
from oryn_edge.services.errors import EdgeError
from oryn_edge.services.storage import SnapshotStore

DELIVERY_ID = re.compile(r"^[A-Za-z0-9-]{1,128}$")


@dataclass(frozen=True, slots=True)
class WebhookHeaders:
    signature: str | None
    delivery_id: str | None
    event_name: str | None
    traceparent: str | None = None


@dataclass(frozen=True, slots=True)
class WebhookResult:
    status: str
    duplicate: bool = False


class GitHubWebhookService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: EdgeSettings,
        github: GitDataClient,
        snapshots: SnapshotStore,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.github = github
        self.snapshots = snapshots
        self.log = structlog.get_logger()

    async def ingest(self, body: bytes, headers: WebhookHeaders) -> WebhookResult:
        if len(body) > self.settings.max_webhook_bytes:
            raise EdgeError("PAYLOAD_TOO_LARGE", "The webhook body exceeds the size limit.", 413)
        if headers.delivery_id is None or DELIVERY_ID.fullmatch(headers.delivery_id) is None:
            raise EdgeError("INVALID_GITHUB_HEADERS", "X-GitHub-Delivery is required.", 400)
        if headers.event_name is None:
            raise EdgeError("INVALID_GITHUB_HEADERS", "X-GitHub-Event is required.", 400)
        if not verify_signature(
            self.settings.github_webhook_secret,
            body,
            headers.signature,
        ):
            raise EdgeError("INVALID_SIGNATURE", "GitHub webhook signature is invalid.", 401)

        body_hash = hashlib.sha256(body).hexdigest()
        duplicate = await self._existing_delivery(headers.delivery_id, body_hash)
        if duplicate:
            return WebhookResult(status="accepted", duplicate=True)
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise EdgeError(
                "INVALID_PAYLOAD", "GitHub webhook body is not valid JSON.", 422
            ) from exc
        if not isinstance(payload, dict):
            raise EdgeError("INVALID_PAYLOAD", "GitHub webhook body must be an object.", 422)

        action = payload.get("action")
        if (
            headers.event_name != "release"
            or not isinstance(action, str)
            or action not in self.settings.release_actions
        ):
            await self._record_ignored(headers, body_hash, action)
            return WebhookResult(status="ignored")

        try:
            repository = payload["repository"]
            release = payload["release"]
            repository_id = int(repository["id"])
            repository_full_name = str(repository["full_name"])
            release_id = int(release["id"])
            tag_name = str(release["tag_name"])
        except (KeyError, TypeError, ValueError) as exc:
            raise EdgeError(
                "INVALID_PAYLOAD",
                "GitHub release payload is missing required identifiers.",
                422,
            ) from exc

        async with self.session_factory() as session:
            project = await session.scalar(
                select(Project).where(
                    Project.github_repository_id == repository_id,
                    Project.active.is_(True),
                )
            )
        if project is None:
            await self._record_ignored(headers, body_hash, action, code="UNKNOWN_PROJECT")
            return WebhookResult(status="ignored")

        try:
            commit_sha = await resolve_tag_commit(
                self.github,
                repository_full_name,
                tag_name,
                project.github_installation_id,
            )
        except (GitHubApiError, ValueError) as exc:
            raise EdgeError(
                "GITHUB_UNAVAILABLE",
                "The release tag could not be resolved to an immutable commit.",
                503,
            ) from exc
        try:
            snapshot = normalized_release(
                payload,
                delivery_id=headers.delivery_id,
                commit_sha=commit_sha,
            )
            snapshot_hash = snapshot_sha256(snapshot)
            snapshot_uri = await self.snapshots.put(
                headers.delivery_id,
                canonical_snapshot_bytes(snapshot),
            )
            event_data = ReleaseDetectedData(
                project_id=project.id,
                delivery_id=headers.delivery_id,
                github_repository_id=repository_id,
                repository_full_name=repository_full_name,
                github_release_id=release_id,
                tag_name=tag_name,
                commit_sha=commit_sha,
                release_url=HttpUrl(str(release["html_url"])),
                source_snapshot=snapshot,
                source_snapshot_uri=snapshot_uri,
                source_snapshot_sha256=snapshot_hash,
                published_at=datetime.fromisoformat(
                    str(release["published_at"]).replace("Z", "+00:00")
                ),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise EdgeError(
                "INVALID_PAYLOAD",
                "GitHub release fields do not match the ingress contract.",
                422,
            ) from exc

        now = datetime.now(UTC)
        event_id = new_ulid()
        envelope = MessageEnvelope(
            id=event_id,
            type=EventType.RELEASE_DETECTED.value,
            source="edge-service",
            subject=f"delivery/{headers.delivery_id}",
            time=now,
            correlation_id=headers.delivery_id,
            causation_id=None,
            traceparent=child_traceparent(headers.traceparent),
            data=event_data.model_dump(mode="json"),
        )
        async with self.session_factory() as session, session.begin():
            session.add(
                WebhookDelivery(
                    delivery_id=headers.delivery_id,
                    event_name=headers.event_name,
                    action=action,
                    body_sha256=body_hash,
                    status="ACCEPTED",
                    normalized_metadata={
                        "repository_id": repository_id,
                        "release_id": release_id,
                        "tag_name": tag_name,
                        "commit_sha": commit_sha,
                        "snapshot_uri": snapshot_uri,
                        "snapshot_sha256": snapshot_hash,
                    },
                    received_at=now,
                    processed_at=now,
                )
            )
            session.add(
                OutboxEvent(
                    event_id=event_id,
                    event_type=EventType.RELEASE_DETECTED.value,
                    payload=envelope.model_dump(mode="json"),
                    state=OutboxState.PENDING.value,
                    attempts=0,
                    next_attempt_at=now,
                )
            )
        return WebhookResult(status="accepted")

    async def _existing_delivery(self, delivery_id: str, body_hash: str) -> bool:
        async with self.session_factory() as session:
            existing = await session.get(WebhookDelivery, delivery_id)
            if existing is None:
                return False
            if existing.body_sha256 != body_hash:
                self.log.error(
                    "github_delivery_payload_conflict",
                    delivery_id=delivery_id,
                    original_body_sha256=existing.body_sha256,
                    new_body_sha256=body_hash,
                )
                raise EdgeError(
                    "DELIVERY_PAYLOAD_CONFLICT",
                    "The delivery ID was already used with different bytes.",
                    409,
                )
            return True

    async def _record_ignored(
        self,
        headers: WebhookHeaders,
        body_hash: str,
        action: object,
        *,
        code: str = "UNSUPPORTED_EVENT",
    ) -> None:
        async with self.session_factory() as session, session.begin():
            session.add(
                WebhookDelivery(
                    delivery_id=headers.delivery_id,
                    event_name=headers.event_name or "unknown",
                    action=action if isinstance(action, str) else None,
                    body_sha256=body_hash,
                    status="IGNORED",
                    normalized_metadata=None,
                    received_at=datetime.now(UTC),
                    processed_at=datetime.now(UTC),
                    rejection_code=code,
                )
            )

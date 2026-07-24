import json
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from oryn_edge.config import EdgeSettings
from oryn_edge.github.signatures import sign_body
from oryn_edge.persistence import Base, OutboxEvent, Project, WebhookDelivery
from oryn_edge.services.errors import EdgeError
from oryn_edge.services.webhooks import GitHubWebhookService, WebhookHeaders


class FakeGit:
    async def get_tag_ref(
        self, repository_full_name: str, tag_name: str, installation_id: int
    ) -> tuple[str, str]:
        return "commit", "c" * 40

    async def get_tag_object(
        self, repository_full_name: str, object_sha: str, installation_id: int
    ) -> tuple[str, str]:
        raise AssertionError("lightweight tag should not dereference")


class MemorySnapshots:
    def __init__(self) -> None:
        self.values: list[bytes] = []

    async def put(self, delivery_id: str, body: bytes) -> str:
        self.values.append(body)
        return f"b2://oryn-drafts-dev/ingress/{delivery_id}/release.json"


@pytest.fixture
async def context(
    tmp_path: Path,
) -> tuple[async_sessionmaker[AsyncSession], GitHubWebhookService, MemorySnapshots]:
    database = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with database.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(database, expire_on_commit=False)
    async with sessions() as session, session.begin():
        session.add(
            Project(
                id="01900000-0000-7000-8000-000000000000",
                github_repository_id=1,
                repository_full_name="owner/repository",
                github_installation_id=7,
                default_branch="main",
                active=True,
            )
        )
    settings = EdgeSettings(
        EDGE_DATABASE_URL="sqlite+aiosqlite:///:memory:",
        GITHUB_WEBHOOK_SECRET="test-secret",
        ORYN_SESSION_SECRET="x" * 32,
        ORYN_SNAPSHOT_ROOT=tmp_path,
        ORYN_COOKIE_SECURE=False,
    )
    snapshots = MemorySnapshots()
    yield sessions, GitHubWebhookService(sessions, settings, FakeGit(), snapshots), snapshots
    await database.dispose()


def release_body() -> bytes:
    return json.dumps(
        {
            "action": "published",
            "repository": {"id": 1, "full_name": "owner/repository"},
            "release": {
                "id": 2,
                "tag_name": "v1",
                "name": "Release",
                "body": "Notes",
                "author": {"login": "reviewer"},
                "html_url": "https://github.com/owner/repository/releases/tag/v1",
                "published_at": "2026-07-23T10:15:30.123Z",
            },
        },
        separators=(",", ":"),
    ).encode()


def headers(body: bytes, delivery_id: str = "delivery-1") -> WebhookHeaders:
    return WebhookHeaders(
        signature=sign_body("test-secret", body),
        delivery_id=delivery_id,
        event_name="release",
    )


async def test_commit_creates_one_delivery_and_outbox(
    context: tuple[
        async_sessionmaker[AsyncSession],
        GitHubWebhookService,
        MemorySnapshots,
    ],
) -> None:
    sessions, service, snapshots = context
    body = release_body()
    first = await service.ingest(body, headers(body))
    second = await service.ingest(body, headers(body))
    assert first.status == "accepted"
    assert second.duplicate
    assert len(snapshots.values) == 1
    async with sessions() as session:
        assert len((await session.scalars(select(WebhookDelivery))).all()) == 1
        rows = (await session.scalars(select(OutboxEvent))).all()
        assert len(rows) == 1
        assert rows[0].payload["type"] == "oryn.release.detected.v1"


async def test_duplicate_id_with_different_body_conflicts(
    context: tuple[
        async_sessionmaker[AsyncSession],
        GitHubWebhookService,
        MemorySnapshots,
    ],
) -> None:
    _, service, _ = context
    body = release_body()
    await service.ingest(body, headers(body))
    changed = body.replace(b"Notes", b"Other")
    with pytest.raises(EdgeError) as caught:
        await service.ingest(changed, headers(changed))
    assert caught.value.status == 409


async def test_signature_fails_before_json_parsing(
    context: tuple[
        async_sessionmaker[AsyncSession],
        GitHubWebhookService,
        MemorySnapshots,
    ],
) -> None:
    _, service, _ = context
    with pytest.raises(EdgeError) as caught:
        await service.ingest(
            b"not-json",
            WebhookHeaders(
                signature="sha256=" + "0" * 64,
                delivery_id="delivery-2",
                event_name="release",
            ),
        )
    assert caught.value.code == "INVALID_SIGNATURE"

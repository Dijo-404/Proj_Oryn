import asyncio
import os
from datetime import UTC, datetime
from typing import Any

import pytest
from oryn_contracts import MessageEnvelope
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from oryn_platform.inbox import InboxMixin, claim_message
from oryn_platform.outbox import OutboxMixin, OutboxRelay, OutboxState

DATABASE_URL = os.getenv("ORYN_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DATABASE_URL is None, reason="ORYN_TEST_DATABASE_URL is not set"),
]


class Base(DeclarativeBase):
    pass


class IntegrationInbox(InboxMixin, Base):
    __tablename__ = "platform_inbox_integration_test"


class IntegrationOutbox(OutboxMixin, Base):
    __tablename__ = "platform_outbox_integration_test"


class RecordingPublisher:
    def __init__(self) -> None:
        self.message_ids: list[str] = []

    async def publish(self, message: MessageEnvelope | dict[str, Any]) -> None:
        envelope = (
            message
            if isinstance(message, MessageEnvelope)
            else MessageEnvelope.model_validate(message)
        )
        self.message_ids.append(envelope.id)


def release_envelope() -> dict[str, Any]:
    return {
        "specversion": "1.0",
        "id": "01J00000000000000000000001",
        "type": "oryn.release.detected.v1",
        "source": "edge-service",
        "subject": "delivery/postgres-integration",
        "time": "2026-07-23T10:15:30.123Z",
        "datacontenttype": "application/json",
        "correlation_id": "postgres-integration",
        "causation_id": None,
        "traceparent": None,
        "attempt": 1,
        "data": {
            "project_id": "01900000-0000-7000-8000-000000000000",
            "delivery_id": "postgres-integration",
            "github_repository_id": 1,
            "repository_full_name": "owner/repository",
            "github_release_id": 2,
            "tag_name": "v1",
            "commit_sha": "a" * 40,
            "release_url": "https://github.com/owner/repository/releases/tag/v1",
            "source_snapshot": {},
            "source_snapshot_uri": "b2://draft/ingress/postgres-integration.json",
            "source_snapshot_sha256": "b" * 64,
            "published_at": "2026-07-23T10:15:30.123Z",
        },
    }


async def test_postgres_inbox_and_concurrent_outbox_relays() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)

        async with sessions() as session, session.begin():
            assert await claim_message(session, IntegrationInbox, "message-1")
        async with sessions() as session, session.begin():
            assert not await claim_message(session, IntegrationInbox, "message-1")
            session.add(
                IntegrationOutbox(
                    event_id="01J00000000000000000000001",
                    event_type="oryn.release.detected.v1",
                    payload=release_envelope(),
                    state=OutboxState.PENDING.value,
                    attempts=0,
                    next_attempt_at=datetime.now(UTC),
                )
            )

        publisher = RecordingPublisher()
        relays = [
            OutboxRelay(sessions, IntegrationOutbox, publisher),
            OutboxRelay(sessions, IntegrationOutbox, publisher),
        ]
        assert sum(await asyncio.gather(*(relay.relay_once() for relay in relays))) == 1
        assert publisher.message_ids == ["01J00000000000000000000001"]

        async with sessions() as session:
            row = await session.scalar(select(IntegrationOutbox))
            assert row is not None
            assert row.state == OutboxState.PUBLISHED.value
            assert row.attempts == 1
    finally:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await engine.dispose()

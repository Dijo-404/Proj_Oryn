from datetime import UTC, datetime
from typing import Any

import pytest
from oryn_contracts import MessageEnvelope
from sqlalchemy import String, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from oryn_platform.ids import new_ulid
from oryn_platform.inbox import InboxMixin, claim_message
from oryn_platform.messaging.retry import RetryPolicy, retry_delay_seconds
from oryn_platform.messaging.topology import COMMAND_BINDINGS
from oryn_platform.outbox import OutboxMixin, OutboxRelay, OutboxState


class Base(DeclarativeBase):
    pass


class Inbox(InboxMixin, Base):
    __tablename__ = "inbox_messages"


class Outbox(OutboxMixin, Base):
    __tablename__ = "outbox_events"
    marker: Mapped[str] = mapped_column(String(20), default="test")


class RecordingPublisher:
    def __init__(self) -> None:
        self.messages: list[MessageEnvelope] = []

    async def publish(self, message: MessageEnvelope | dict[str, Any]) -> None:
        self.messages.append(
            message
            if isinstance(message, MessageEnvelope)
            else MessageEnvelope.model_validate(message)
        )


@pytest.fixture
async def sessions() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


def envelope() -> dict[str, Any]:
    return {
        "specversion": "1.0",
        "id": "01J00000000000000000000000",
        "type": "oryn.release.detected.v1",
        "source": "edge-service",
        "subject": "delivery/test",
        "time": "2026-07-23T10:15:30.123Z",
        "datacontenttype": "application/json",
        "correlation_id": "test",
        "causation_id": None,
        "traceparent": None,
        "attempt": 1,
        "data": {
            "project_id": "01900000-0000-7000-8000-000000000000",
            "delivery_id": "test",
            "github_repository_id": 1,
            "repository_full_name": "owner/repository",
            "github_release_id": 2,
            "tag_name": "v1",
            "commit_sha": "a" * 40,
            "release_url": "https://github.com/owner/repository/releases/tag/v1",
            "source_snapshot": {},
            "source_snapshot_uri": "b2://draft/ingress/test.json",
            "source_snapshot_sha256": "b" * 64,
            "published_at": "2026-07-23T10:15:30.123Z",
        },
    }


def test_ulids_have_frozen_contract_shape_and_sort_by_time() -> None:
    first = new_ulid(timestamp_ms=1)
    second = new_ulid(timestamp_ms=2)
    assert len(first) == 26
    assert first < second


def test_retry_is_bounded_deterministic_and_nonzero() -> None:
    policy = RetryPolicy(max_attempts=4, jitter_ratio=0.2)
    assert retry_delay_seconds("message", 1, policy) == retry_delay_seconds("message", 1, policy)
    assert retry_delay_seconds("message", 1, policy) > 0
    with pytest.raises(ValueError):
        retry_delay_seconds("message", 4, policy)


def test_frozen_topology_has_every_command_queue() -> None:
    assert len(COMMAND_BINDINGS) == 9
    assert {item.routing_key for item in COMMAND_BINDINGS} >= {
        "generation.script",
        "assembly",
        "provenance.finalize",
        "delivery.publish",
    }


async def test_inbox_claim_distinguishes_duplicate(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session, session.begin():
        assert await claim_message(session, Inbox, "message-1")
    async with sessions() as session, session.begin():
        assert not await claim_message(session, Inbox, "message-1")
    async with sessions() as session:
        assert len((await session.scalars(select(Inbox))).all()) == 1


async def test_outbox_relay_publishes_and_marks_confirmed(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session, session.begin():
        session.add(
            Outbox(
                event_id="01J00000000000000000000000",
                event_type="oryn.release.detected.v1",
                payload=envelope(),
                state=OutboxState.PENDING.value,
                attempts=0,
                next_attempt_at=datetime.now(UTC),
            )
        )
    publisher = RecordingPublisher()
    relay = OutboxRelay(sessions, Outbox, publisher)
    assert await relay.relay_once() == 1
    assert len(publisher.messages) == 1
    async with sessions() as session:
        row = await session.get(Outbox, "01J00000000000000000000000")
        assert row is not None
        assert row.state == OutboxState.PUBLISHED.value
        assert row.published_at is not None

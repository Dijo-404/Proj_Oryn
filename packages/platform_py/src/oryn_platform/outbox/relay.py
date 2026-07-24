"""Crash-resumable, skip-locked outbox relay."""

from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from oryn_contracts import MessageEnvelope
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oryn_platform.messaging.publisher import MessagePublisher

from .models import OutboxState


class OutboxRecord(Protocol):
    event_id: str
    event_type: str
    payload: dict[str, Any]
    state: str
    attempts: int
    next_attempt_at: datetime
    published_at: datetime | None
    last_error: str | None


class OutboxRelay:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        model: type[Any],
        publisher: MessagePublisher,
        *,
        batch_size: int = 50,
        max_attempts: int = 10,
    ) -> None:
        self.session_factory = session_factory
        self.model = model
        self.publisher = publisher
        self.batch_size = batch_size
        self.max_attempts = max_attempts

    def _pending_statement(self, now: datetime) -> Select[tuple[Any]]:
        return (
            select(self.model)
            .where(
                self.model.state.in_([OutboxState.PENDING.value, OutboxState.FAILED.value]),
                self.model.next_attempt_at <= now,
                self.model.attempts < self.max_attempts,
            )
            .order_by(self.model.created_at)
            .limit(self.batch_size)
            .with_for_update(skip_locked=True)
        )

    async def relay_once(self) -> int:
        now = datetime.now(UTC)
        published = 0
        async with self.session_factory() as session, session.begin():
            rows = (await session.scalars(self._pending_statement(now))).all()
            for raw_row in rows:
                row: OutboxRecord = raw_row
                row.state = OutboxState.PUBLISHING.value
                row.attempts += 1
                try:
                    await self.publisher.publish(MessageEnvelope.model_validate(row.payload))
                except Exception as exc:
                    row.state = OutboxState.FAILED.value
                    row.last_error = type(exc).__name__
                    delay = min(2 ** min(row.attempts, 10), 300)
                    row.next_attempt_at = now + timedelta(seconds=delay)
                else:
                    row.state = OutboxState.PUBLISHED.value
                    row.published_at = now
                    row.last_error = None
                    published += 1
        return published

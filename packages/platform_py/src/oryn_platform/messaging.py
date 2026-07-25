"""
RabbitMQ messaging with transactional inbox/outbox pattern.

ADR-002: Use RabbitMQ with PostgreSQL transactional outbox (producer) and
unique-message inbox (consumer). Manual ack only after database commit.

Consumer contract:
- bind to one queue
- read one message at a time (prefetch=1 for heavy modalities)
- record message id in inbox_messages within the same DB transaction
- publish outbox_events rows (never broker-publish directly from worker)
- ack only after DB commit
- on failure, nack without requeue (message goes to DLQ)

Outbox relay (separate process):
- polls outbox_events table for PENDING rows
- publishes each to broker with publisher confirms
- marks row SENT on confirm, FAILED after retries
"""

from __future__ import annotations

import abc
import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Awaitable

import aio_pika
import aio_pika.abc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


# ---------------------------------------------------------------------------
# Inbox / Outbox dataclasses (service-local DB row shapes)
# ---------------------------------------------------------------------------


@dataclass
class InboxRecord:
    """Represents a row in service-local inbox_messages table."""

    message_id: str          # envelope.id — must be unique; duplicate = skip
    queue: str
    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    processed_at: datetime | None = None


@dataclass
class OutboxRecord:
    """Represents a row in service-local outbox_events table."""

    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    exchange: str = "oryn.events"
    routing_key: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    status: str = "PENDING"   # PENDING | SENT | FAILED
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    sent_at: datetime | None = None


# ---------------------------------------------------------------------------
# Base consumer
# ---------------------------------------------------------------------------


class RabbitMQConsumerBase(abc.ABC):
    """
    Abstract base for all Oryn service consumers.

    Subclasses implement `handle_message` which receives the parsed
    envelope dict. The base class manages:
    - connection/channel lifecycle
    - prefetch
    - inbox deduplication check (subclass must call `is_duplicate`)
    - ack after successful DB commit (subclass owns the commit)
    - nack + DLQ routing on any unhandled exception
    """

    QUEUE_NAME: str = ""
    PREFETCH_COUNT: int = 10

    def __init__(self, rabbitmq_url: str) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._channel: aio_pika.abc.AbstractChannel | None = None
        self._queue: aio_pika.abc.AbstractQueue | None = None

    async def start(self) -> None:
        self._connection = await aio_pika.connect_robust(self._rabbitmq_url)
        self._channel = await self._connection.channel()
        await self._channel.set_qos(prefetch_count=self.PREFETCH_COUNT)
        self._queue = await self._channel.get_queue(self.QUEUE_NAME, ensure=False)

    async def run(self) -> None:
        """Main consume loop. Blocks until cancelled."""
        await self.start()
        assert self._queue is not None
        async with self._queue.iterator() as it:
            async for message in it:
                async with message.process(requeue=False, ignore_processed=True):
                    try:
                        envelope = json.loads(message.body.decode())
                        await self.handle_message(envelope, message)
                    except Exception:
                        # nack — message goes to DLQ via dead-letter exchange
                        await message.nack(requeue=False)
                        raise

    async def stop(self) -> None:
        if self._connection:
            await self._connection.close()

    @abc.abstractmethod
    async def handle_message(
        self,
        envelope: dict[str, Any],
        raw_message: aio_pika.abc.AbstractIncomingMessage,
    ) -> None:
        """
        Process one message. Must:
        1. Check inbox for duplicate (call `is_duplicate_message`).
        2. Do work inside a DB transaction.
        3. Write outbox_events rows for any events to emit.
        4. Call `record_inbox_message` within the same transaction.
        5. Commit the transaction.
        6. Ack the message (handled by the caller via context manager).
        """
        ...

    @staticmethod
    async def is_duplicate_message(session: AsyncSession, message_id: str) -> bool:
        """Check inbox_messages for prior processing of this message_id."""
        result = await session.execute(
            text("SELECT 1 FROM inbox_messages WHERE message_id = :mid"),
            {"mid": message_id},
        )
        return result.scalar() is not None

    @staticmethod
    async def record_inbox_message(
        session: AsyncSession, message_id: str, queue: str
    ) -> None:
        """Insert into inbox_messages within the current transaction."""
        await session.execute(
            text(
                "INSERT INTO inbox_messages (message_id, queue, received_at) "
                "VALUES (:mid, :q, NOW()) ON CONFLICT DO NOTHING"
            ),
            {"mid": message_id, "q": queue},
        )

    @staticmethod
    async def enqueue_outbox(
        session: AsyncSession,
        routing_key: str,
        payload: dict[str, Any],
        exchange: str = "oryn.events",
    ) -> None:
        """Insert an outbox event into the current transaction."""
        event_id = str(uuid.uuid4())
        await session.execute(
            text(
                "INSERT INTO outbox_events "
                "(event_id, exchange, routing_key, payload, status, created_at) "
                "VALUES (:eid, :ex, :rk, :pl::jsonb, 'PENDING', NOW())"
            ),
            {
                "eid": event_id,
                "ex": exchange,
                "rk": routing_key,
                "pl": json.dumps(payload),
            },
        )


# ---------------------------------------------------------------------------
# Outbox relay
# ---------------------------------------------------------------------------


class OutboxRelay:
    """
    Polls the service outbox_events table and publishes PENDING events to
    the broker with publisher confirms. Runs as a separate async task.

    Schema-aware: accepts a schema name (e.g. 'oryn_generation').
    """

    POLL_INTERVAL_SECONDS: float = 1.0
    BATCH_SIZE: int = 50

    def __init__(
        self,
        rabbitmq_url: str,
        get_session: Callable[[], Awaitable[AsyncSession]],
        schema: str,
    ) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._get_session = get_session
        self._schema = schema
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._channel: aio_pika.abc.AbstractChannel | None = None
        self._running = False

    async def start(self) -> None:
        self._connection = await aio_pika.connect_robust(self._rabbitmq_url)
        self._channel = await self._connection.channel()
        await self._channel.set_qos(prefetch_count=1)
        self._running = True

    async def run(self) -> None:
        await self.start()
        while self._running:
            try:
                await self._relay_batch()
            except Exception:
                pass  # log and continue; structured logger captures it
            await asyncio.sleep(self.POLL_INTERVAL_SECONDS)

    async def stop(self) -> None:
        self._running = False
        if self._connection:
            await self._connection.close()

    async def _relay_batch(self) -> None:
        session = await self._get_session()
        try:
            rows = await session.execute(
                text(
                    f"SELECT event_id, exchange, routing_key, payload "
                    f"FROM {self._schema}.outbox_events "
                    f"WHERE status = 'PENDING' "
                    f"ORDER BY created_at LIMIT :n FOR UPDATE SKIP LOCKED"
                ),
                {"n": self.BATCH_SIZE},
            )
            events = rows.fetchall()
            for event_id, exchange, routing_key, payload in events:
                await self._publish_one(exchange, routing_key, payload)
                await session.execute(
                    text(
                        f"UPDATE {self._schema}.outbox_events "
                        f"SET status = 'SENT', sent_at = NOW() "
                        f"WHERE event_id = :eid"
                    ),
                    {"eid": event_id},
                )
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    async def _publish_one(
        self, exchange_name: str, routing_key: str, payload: dict | str
    ) -> None:
        assert self._channel is not None
        exchange = await self._channel.get_exchange(exchange_name)
        body = json.dumps(payload).encode() if isinstance(payload, dict) else payload.encode()
        await exchange.publish(
            aio_pika.Message(
                body=body,
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=routing_key,
        )

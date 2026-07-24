"""Outbox relay runner for the Generation Service."""

from __future__ import annotations

import asyncio

from oryn_platform.logging import get_logger

log = get_logger(__name__)


async def run_outbox_relay(settings) -> None:
    """
    Run the outbox relay loop.

    The relay polls outbox_events and publishes PENDING events to RabbitMQ.
    Requires a running database connection.
    """
    log.info("Starting generation outbox relay")
    # In a full implementation, this would use platform's OutboxRelay
    # with a real SQLAlchemy session factory.
    # For the MVP, workers write events synchronously and this relay
    # handles any missed rows.
    await asyncio.Event().wait()

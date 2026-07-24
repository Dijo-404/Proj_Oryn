"""Publisher-confirmed message publication."""

import json
from collections.abc import Mapping
from typing import Any, Protocol

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractExchange
from oryn_contracts import EventType, MessageEnvelope, validate_message

from .connection import RabbitConnection
from .topology import COMMANDS_EXCHANGE, EVENTS_EXCHANGE

COMMAND_ROUTES = {
    EventType.GENERATION_SCRIPT_REQUESTED: "generation.script",
    EventType.GENERATION_IMAGE_REQUESTED: "generation.image",
    EventType.GENERATION_VOICE_REQUESTED: "generation.voice",
    EventType.GENERATION_SCORE_REQUESTED: "generation.score",
    EventType.GENERATION_VIDEO_REQUESTED: "generation.video",
    EventType.ASSEMBLY_REQUESTED: "assembly",
    EventType.PROVENANCE_PREPARE_REQUESTED: "provenance.prepare",
    EventType.PROVENANCE_FINALIZE_REQUESTED: "provenance.finalize",
    EventType.PUBLICATION_REQUESTED: "delivery.publish",
}


class MessagePublisher(Protocol):
    async def publish(self, message: MessageEnvelope | Mapping[str, Any]) -> None: ...


class AioPikaPublisher:
    def __init__(self, connection: RabbitConnection) -> None:
        self.connection = connection
        self._channel: AbstractChannel | None = None
        self._events: AbstractExchange | None = None
        self._commands: AbstractExchange | None = None

    async def _ensure_channel(self) -> None:
        if self._channel is not None and not self._channel.is_closed:
            return
        connection = await self.connection.connect()
        self._channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
        self._events = await self._channel.get_exchange(EVENTS_EXCHANGE, ensure=True)
        self._commands = await self._channel.get_exchange(COMMANDS_EXCHANGE, ensure=True)

    async def publish(self, message: MessageEnvelope | Mapping[str, Any]) -> None:
        envelope_value = (
            message
            if isinstance(message, MessageEnvelope)
            else MessageEnvelope.model_validate(message)
        )
        validate_message(envelope_value.model_dump(mode="json"))
        await self._ensure_channel()
        event_type = EventType(envelope_value.type)
        if event_type in COMMAND_ROUTES:
            exchange = self._commands
            routing_key = COMMAND_ROUTES[event_type]
        else:
            exchange = self._events
            routing_key = envelope_value.type
        if exchange is None:
            raise RuntimeError("publisher channel has no declared exchange")
        body = json.dumps(
            envelope_value.model_dump(mode="json"),
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        await exchange.publish(
            aio_pika.Message(
                body=body,
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                message_id=envelope_value.id,
                correlation_id=envelope_value.correlation_id,
                headers={
                    "traceparent": envelope_value.traceparent,
                    "oryn-attempt": envelope_value.attempt,
                },
            ),
            routing_key=routing_key,
            mandatory=True,
        )

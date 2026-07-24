"""Envelope and type-directed payload validation."""

from typing import Any

from pydantic import ValidationError

from .envelope import MessageEnvelope
from .events import EVENT_DATA_MODELS, EventType
from .values import StrictModel


class UnknownEventTypeError(ValueError):
    pass


def validate_message(value: bytes | str | dict[str, Any]) -> tuple[MessageEnvelope, StrictModel]:
    if isinstance(value, (bytes, str)):
        envelope = MessageEnvelope.model_validate_json(value)
    else:
        envelope = MessageEnvelope.model_validate(value)
    try:
        event_type = EventType(envelope.type)
        model = EVENT_DATA_MODELS[event_type]
    except (ValueError, KeyError) as exc:
        raise UnknownEventTypeError(f"unsupported bound event type: {envelope.type}") from exc
    try:
        payload = model.model_validate(envelope.data)
    except ValidationError:
        raise
    return envelope, payload

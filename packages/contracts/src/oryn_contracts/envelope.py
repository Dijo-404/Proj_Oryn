"""CloudEvents-like Oryn v1 envelope."""

from typing import Any, Literal

from pydantic import Field

from .types import MessageId, UtcDatetime
from .values import StrictModel


class MessageEnvelope(StrictModel):
    specversion: Literal["1.0"] = "1.0"
    id: MessageId
    type: str = Field(min_length=1, pattern=r"^oryn\.[a-z0-9.]+\.v1$")
    source: Literal[
        "edge-service",
        "workflow-service",
        "generation-service",
        "assembly-service",
        "provenance-service",
        "delivery-service",
    ]
    subject: str = Field(pattern=r"^(?:delivery|run)/[^/\s]+$")
    time: UtcDatetime
    datacontenttype: Literal["application/json"] = "application/json"
    correlation_id: str = Field(min_length=1)
    causation_id: str | None = Field(default=None, min_length=1)
    traceparent: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{2}-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$",
    )
    attempt: int = Field(default=1, ge=1)
    data: dict[str, Any]

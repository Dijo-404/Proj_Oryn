"""Strict scalar types shared by Oryn v1 contracts."""

from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator, Field, PlainSerializer, WithJsonSchema


def _require_utc(value: Any) -> Any:
    if isinstance(value, str):
        if not value.endswith("Z"):
            raise ValueError("timestamp must be an RFC 3339 UTC value with a Z suffix")
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp must be valid RFC 3339") from exc
    return value


def _validate_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise ValueError("timestamp must be timezone-aware UTC")
    return value.astimezone(UTC)


def _serialize_utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


UtcDatetime = Annotated[
    datetime,
    BeforeValidator(_require_utc),
    AfterValidator(_validate_utc),
    PlainSerializer(_serialize_utc, return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "date-time", "pattern": r"Z$"}),
]

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
GitSha = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
B2Uri = Annotated[str, Field(pattern=r"^b2://[^/\s]+/.+$")]
CrossServiceId = Annotated[
    str,
    Field(
        min_length=1,
        pattern=(
            r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-"
            r"[0-9a-f]{12}|[0-9A-HJKMNP-TV-Z]{26})$"
        ),
    ),
]
MessageId = Annotated[str, Field(min_length=1, max_length=128)]
NonEmptyString = Annotated[str, Field(min_length=1)]
MoneyMicrousd = Annotated[int, Field(ge=0)]

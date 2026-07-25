"""RFC 8785 JSON Canonicalization Scheme boundary."""

from __future__ import annotations

import json
import math
from decimal import Decimal
from typing import Any

import rfc8785


class CanonicalizationError(ValueError):
    pass


def strict_json_loads(raw: str | bytes) -> Any:
    """Parse JSON while rejecting duplicate members and non-finite numbers."""

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise CanonicalizationError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_number(value: str) -> None:
        raise CanonicalizationError(f"non-finite number: {value}")

    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid_number)
    except (json.JSONDecodeError, TypeError) as exc:
        raise CanonicalizationError("invalid JSON") from exc


def _validate(value: Any, path: str = "$") -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise CanonicalizationError(f"non-finite number at {path}")
    if isinstance(value, Decimal):
        raise CanonicalizationError(f"Decimal values must be serialized as JSON strings at {path}")
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise CanonicalizationError(f"non-string object key at {path}")
            _validate(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _validate(child, f"{path}[{index}]")


def canonicalize_json(value: Any) -> bytes:
    """Return RFC 8785/JCS bytes using the maintained ``rfc8785`` package."""
    _validate(value)
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError) as exc:
        raise CanonicalizationError("value cannot be represented as RFC 8785 JSON") from exc

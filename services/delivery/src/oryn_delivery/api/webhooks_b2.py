from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Callable


def verify_b2_signature(raw: bytes, header: str | None, secret: str) -> bool:
    if not header or not header.startswith("v1=") or len(secret) != 32:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[3:])


def router(secret: str, enqueue: Callable[[dict], None], seen: set[str]) -> Any:
    # Keep signature verification importable in minimal/offline test environments.
    from fastapi import APIRouter, HTTPException, Request

    api = APIRouter()

    @api.post("/webhooks/b2", status_code=200)
    async def b2_webhook(request: Request) -> dict[str, bool]:
        raw = await request.body()
        if len(raw) > 1_000_000 or not verify_b2_signature(
            raw, request.headers.get("X-Bz-Event-Notification-Signature"), secret
        ):
            raise HTTPException(status_code=401, detail="invalid notification signature")
        try:
            payload = json.loads(raw)
            events = payload.get("events", [])
            if not isinstance(events, list) or len(events) > 100:
                raise ValueError
        except (ValueError, TypeError, json.JSONDecodeError):
            raise HTTPException(status_code=422, detail="invalid notification payload") from None
        for event in events:
            event_id, name = event.get("eventId"), event.get("objectName", "")
            if isinstance(event_id, str) and event_id not in seen and name.startswith("_events/"):
                seen.add(event_id)  # production repository insert is unique and transactional
                enqueue(event)
        return {"accepted": True}

    return api

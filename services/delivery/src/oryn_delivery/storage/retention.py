from datetime import datetime, timezone


def require_retention(mode: str, retain_until: str) -> tuple[str, datetime]:
    if mode not in {"governance", "compliance"}:
        raise ValueError("unknown retention mode")
    value = datetime.fromisoformat(retain_until.replace("Z", "+00:00"))
    if value.tzinfo is None or value <= datetime.now(timezone.utc):
        raise ValueError("retain_until must be a future timezone-aware timestamp")
    return mode, value

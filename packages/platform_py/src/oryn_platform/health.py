"""
Liveness and readiness probe helpers.

Services expose /health/live (always 200) and /health/ready (200 or 503).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Awaitable


@dataclass
class HealthStatus:
    """Aggregated readiness status."""

    ready: bool = True
    checks: dict[str, bool] = field(default_factory=dict)
    details: dict[str, str] = field(default_factory=dict)

    def add_check(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks[name] = ok
        if detail:
            self.details[name] = detail
        if not ok:
            self.ready = False


def liveness_response() -> dict:
    """Always returns healthy."""
    return {"status": "ok"}


def readiness_response(status: HealthStatus) -> tuple[dict, int]:
    """Returns (body, http_status_code)."""
    body = {
        "status": "ready" if status.ready else "degraded",
        "checks": status.checks,
    }
    if status.details:
        body["details"] = status.details
    code = 200 if status.ready else 503
    return body, code

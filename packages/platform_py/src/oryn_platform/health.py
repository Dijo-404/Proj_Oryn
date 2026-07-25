"""Synchronous probe responses and composable dependency readiness checks."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field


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


def liveness_response() -> dict[str, str]:
    """Always returns healthy."""
    return {"status": "ok"}


def readiness_response(status: HealthStatus) -> tuple[dict[str, object], int]:
    """Returns (body, http_status_code)."""
    body: dict[str, object] = {
        "status": "ready" if status.ready else "degraded",
        "checks": status.checks,
    }
    if status.details:
        body["details"] = status.details
    code = 200 if status.ready else 503
    return body, code


HealthCheck = Callable[[], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class HealthResult:
    ready: bool
    checks: dict[str, str]


async def check_readiness(
    checks: dict[str, HealthCheck], *, timeout_seconds: float = 2.0
) -> HealthResult:
    results: dict[str, str] = {}

    async def run(name: str, check: HealthCheck) -> None:
        try:
            async with asyncio.timeout(timeout_seconds):
                await check()
        except Exception as exc:
            results[name] = type(exc).__name__
        else:
            results[name] = "ok"

    await asyncio.gather(*(run(name, check) for name, check in checks.items()))
    return HealthResult(ready=all(value == "ok" for value in results.values()), checks=results)

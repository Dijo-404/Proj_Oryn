"""Composable dependency readiness checks."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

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

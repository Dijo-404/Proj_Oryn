"""
Video worker — oryn.generation.video.requested.v1 (P2-08 stretch).

Per ADR-005 and P2-08: This worker exists but is DISABLED by default.
Policy defaults enabled: false. This worker must NOT be a prerequisite for the MVP.
"""

from __future__ import annotations

import asyncio
from typing import Any

from oryn_generation.config import Settings
from oryn_platform.logging import get_logger

log = get_logger(__name__)


class VideoWorker:
    QUEUE_NAME = "oryn.commands.generation.video"
    PREFETCH_COUNT = 1

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        log.info("VideoWorker initialized — disabled in MVP (policy enabled: false)")

    async def run(self) -> None:
        log.info("VideoWorker ready (disabled — no-op)", queue=self.QUEUE_NAME)
        await asyncio.Event().wait()

    async def stop(self) -> None:
        pass

    async def process(self, envelope: dict[str, Any]) -> dict[str, Any]:
        """
        Video generation is disabled in the MVP.

        Returns a failure with UNSUPPORTED_INPUT.
        """
        data = envelope.get("data", {})
        run_id = str(data.get("run_id", ""))
        step_id = str(data.get("step_id", ""))
        idempotency_key = str(data.get("idempotency_key", ""))
        input_hash = str(data.get("input_hash", ""))

        from datetime import datetime, timezone

        occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        return {
            "type": "oryn.generation.video.failed.v1",
            "data": {
                "idempotency_key": idempotency_key,
                "input_hash": input_hash,
                "failure": {
                    "run_id": run_id,
                    "step_id": step_id,
                    "stage": "generation.video",
                    "code": "UNSUPPORTED_INPUT",
                    "retryable": False,
                    "attempt": 1,
                    "safe_message": "Video generation is disabled in this policy configuration.",
                    "occurred_at": occurred_at,
                },
            },
        }

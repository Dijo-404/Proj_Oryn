"""Score worker — oryn.generation.score.requested.v1 (P2-08, optional)."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from oryn_generation.config import Settings
from oryn_generation.policy import load_policy
from oryn_generation.providers.registry import build_chain
from oryn_generation.storage import build_storage_backend
from oryn_generation.workers.image import _run_chain, _failure_response
from oryn_generation.workers.voice import _validate_audio
from oryn_platform.logging import get_logger

log = get_logger(__name__)


class ScoreWorker:
    QUEUE_NAME = "oryn.commands.generation.score"
    PREFETCH_COUNT = 3

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._storage = build_storage_backend(settings)
        self._policy = load_policy(settings.oryn_provider_policy_path)
        self._chain = build_chain(self._policy, "score", settings)

    async def run(self) -> None:
        log.info("ScoreWorker ready", queue=self.QUEUE_NAME)
        await asyncio.Event().wait()

    async def stop(self) -> None:
        pass

    async def process(self, envelope: dict[str, Any]) -> dict[str, Any]:
        data = envelope.get("data", {})
        run_id = str(data.get("run_id", ""))
        step_id = str(data.get("step_id", ""))
        idempotency_key = str(data.get("idempotency_key", ""))
        input_hash = str(data.get("input_hash", ""))
        deadline_at = datetime.fromisoformat(
            str(data.get("deadline_at", "")).replace("Z", "+00:00")
        )
        remaining_budget = int(data.get("remaining_budget_microusd", 0))

        # Score prompt is mood/style only — no release claims or secrets
        mood_hint = str(data.get("mood", "uplifting technology"))

        request = {
            "modality": "score",
            "mood": mood_hint,
            "input_hash": input_hash,
            "model": "",
        }

        attempts, result = await _run_chain(self._chain, request, deadline_at, remaining_budget)

        if result is None:
            return _failure_response(
                idempotency_key,
                input_hash,
                run_id,
                step_id,
                "generation.score",
                len(attempts),
                "PROVIDER_EXHAUSTED",
                "All configured score providers failed.",
            )

        try:
            ext, media_type, duration_ms = _validate_audio(
                result.data, self._settings.oryn_max_draft_bytes
            )
        except ValueError:
            return _failure_response(
                idempotency_key,
                input_hash,
                run_id,
                step_id,
                "generation.score",
                len(attempts),
                "MEDIA_VALIDATION_FAILED",
                "Generated score audio failed validation.",
            )

        key = f"runs/{run_id}/audio/score.{ext}"
        stored = self._storage.put_file(key, result.data)
        self._storage.head(key)

        manifest_key = f"runs/{run_id}/genblaze/{step_id}/manifest.json"
        stored_manifest = self._storage.put_file(
            manifest_key, json.dumps(result.genblaze_manifest).encode()
        )

        completed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        total_cost = sum(a.get("actual_cost_microusd", 0) for a in attempts)

        return {
            "type": "oryn.generation.score.completed.v1",
            "data": {
                "run_id": run_id,
                "step_id": step_id,
                "modality": "score",
                "idempotency_key": idempotency_key,
                "input_hash": input_hash,
                "artifact": {
                    "artifact_id": str(uuid.uuid4()),
                    "kind": "background_score",
                    "uri": stored.uri,
                    "sha256": stored.sha256,
                    "media_type": media_type,
                    "size_bytes": stored.size_bytes,
                    "duration_ms": duration_ms,
                },
                "genblaze_manifest": {
                    "artifact_id": str(uuid.uuid4()),
                    "kind": "genblaze_manifest",
                    "uri": stored_manifest.uri,
                    "sha256": stored_manifest.sha256,
                    "media_type": "application/json",
                    "size_bytes": stored_manifest.size_bytes,
                },
                "provider_attempts": attempts,
                "actual_cost_microusd": total_cost,
                "completed_at": completed_at,
            },
        }

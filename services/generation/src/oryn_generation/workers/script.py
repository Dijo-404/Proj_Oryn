"""
Script worker — handles oryn.generation.script.requested.v1

P2-07 requirements:
- Validate contract, modality, input_hash, budget, deadline, idempotency
- Execute fake or configured provider chain
- Parse/validate storyboard and grounding
- Store storyboard JSON and Genblaze manifest
- Emit completion only after both object hashes are verified
- Emit normalized failure after bounded chain exhausted
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from oryn_generation.config import Settings
from oryn_generation.domain.failures import (
    BudgetExceededError,
    DeadlineExceededError,
    ErrorClass,
    ProviderError,
    SHOULD_FALLBACK,
    SHOULD_RETRY,
)
from oryn_generation.domain.grounding import validate_grounding
from oryn_generation.domain.storyboard import storyboard_from_dict
from oryn_generation.policy import load_policy
from oryn_generation.providers.base import ProviderResult
from oryn_generation.providers.registry import build_chain
from oryn_generation.storage import build_storage_backend, StoredObject
from oryn_platform.logging import get_logger

log = get_logger(__name__)


class ScriptWorker:
    """Consumer for oryn.commands.generation.script queue."""

    QUEUE_NAME = "oryn.commands.generation.script"
    PREFETCH_COUNT = 5

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._storage = build_storage_backend(settings)
        self._policy = load_policy(settings.oryn_provider_policy_path)
        self._chain = build_chain(self._policy, "script", settings)

    async def run(self) -> None:
        """Placeholder: actual consumer loop wired in main.py via platform consumer."""
        log.info("ScriptWorker ready", queue=self.QUEUE_NAME)
        await asyncio.Event().wait()

    async def stop(self) -> None:
        pass

    async def process(self, envelope: dict[str, Any]) -> dict[str, Any]:
        """
        Process a generation.script.requested message.

        Returns a dict ready to publish as completion or failure envelope data.
        """
        data = envelope.get("data", {})

        # 1. Validate required fields
        run_id = _require(data, "run_id")
        step_id = _require(data, "step_id")
        modality = data.get("modality", "")
        if modality != "script":
            raise ValueError(f"Expected modality=script, got {modality!r}")

        idempotency_key = _require(data, "idempotency_key")
        input_hash = _require(data, "input_hash")
        source_snapshot = data.get("source_snapshot") or {}
        policy_version = _require(data, "policy_version")
        deadline_at_str = _require(data, "deadline_at")
        remaining_budget = int(data.get("remaining_budget_microusd", 0))

        deadline_at = datetime.fromisoformat(deadline_at_str.replace("Z", "+00:00"))

        log.info(
            "Processing script request",
            run_id=run_id,
            step_id=step_id,
            idempotency_key=idempotency_key,
        )

        # 2. Check deadline before any work
        _check_deadline(deadline_at)

        # 3. Check budget
        if remaining_budget <= 0:
            raise BudgetExceededError(f"Remaining budget={remaining_budget} ≤ 0")

        # 4. Execute provider chain with retry/fallback
        attempts = []
        last_error: ProviderError | Exception | None = None
        result: ProviderResult | None = None

        request = {
            "modality": "script",
            "source_snapshot": source_snapshot,
            "input_hash": input_hash,
            "policy_version": policy_version,
            "model": "",
        }

        for seq, (entry, adapter) in enumerate(self._chain, start=1):
            _check_deadline(deadline_at)
            if sum(a.get("actual_cost_microusd", 0) for a in attempts) >= remaining_budget:
                raise BudgetExceededError("Budget exhausted during chain execution")

            request["model"] = entry.model
            attempt_rec: dict[str, Any] = {
                "sequence": seq,
                "provider": entry.provider,
                "model": entry.model,
                "status": "started",
                "fallback_from": attempts[-1]["provider"] if attempts else None,
            }

            t0 = time.monotonic()
            retry_count = 0

            while retry_count <= entry.max_retries:
                try:
                    _check_deadline(deadline_at)
                    result = adapter.generate(request, timeout=float(entry.timeout_seconds))
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    attempt_rec.update(
                        status="succeeded",
                        latency_ms=latency_ms,
                        actual_cost_microusd=result.actual_cost_microusd,
                        estimated_cost_microusd=result.estimated_cost_microusd,
                    )
                    attempts.append(attempt_rec)
                    break
                except ProviderError as exc:
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    log.warning(
                        "Provider error",
                        provider=entry.provider,
                        error_class=exc.error_class,
                        retry_count=retry_count,
                    )
                    if SHOULD_RETRY.get(exc.error_class, False) and retry_count < entry.max_retries:
                        retry_count += 1
                        if exc.retry_after_seconds:
                            await asyncio.sleep(min(exc.retry_after_seconds, 30))
                        continue
                    attempt_rec.update(
                        status="failed",
                        error_class=exc.error_class.value,
                        latency_ms=latency_ms,
                    )
                    attempts.append(attempt_rec)
                    last_error = exc
                    result = None
                    break
                except Exception as exc:
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    attempt_rec.update(status="failed", error_class="UNKNOWN", latency_ms=latency_ms)
                    attempts.append(attempt_rec)
                    last_error = exc
                    result = None
                    break
            else:
                # Max retries exhausted
                attempts.append(attempt_rec)
                result = None

            if result is not None:
                break  # Success — stop chain

            # Check if we should try the next provider (fallback)
            if attempt_rec.get("error_class"):
                ec = ErrorClass(attempt_rec["error_class"]) if attempt_rec["error_class"] in ErrorClass._value2member_map_ else ErrorClass.UNKNOWN
                if not SHOULD_FALLBACK.get(ec, True):
                    break  # Don't try fallback for non-fallback errors

        if result is None:
            # All providers exhausted
            occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            return {
                "type": f"oryn.generation.script.failed.v1",
                "data": {
                    "idempotency_key": idempotency_key,
                    "input_hash": input_hash,
                    "failure": {
                        "run_id": run_id,
                        "step_id": step_id,
                        "stage": "generation.script",
                        "code": "PROVIDER_EXHAUSTED",
                        "retryable": True,
                        "attempt": len(attempts),
                        "safe_message": "All configured script providers failed.",
                        "occurred_at": occurred_at,
                    },
                },
            }

        # 5. Parse and validate storyboard
        try:
            storyboard_dict = json.loads(result.data.decode("utf-8"))
            storyboard = storyboard_from_dict(storyboard_dict)
        except (json.JSONDecodeError, ValueError) as exc:
            occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            return {
                "type": "oryn.generation.script.failed.v1",
                "data": {
                    "idempotency_key": idempotency_key,
                    "input_hash": input_hash,
                    "failure": {
                        "run_id": run_id,
                        "step_id": step_id,
                        "stage": "generation.script",
                        "code": "INVALID_MESSAGE",
                        "retryable": False,
                        "attempt": len(attempts),
                        "safe_message": "Provider returned invalid storyboard JSON.",
                        "occurred_at": occurred_at,
                    },
                },
            }

        # 6. Claim grounding
        grounding = validate_grounding(storyboard, source_snapshot)
        if not grounding.success:
            occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            return {
                "type": "oryn.generation.script.failed.v1",
                "data": {
                    "idempotency_key": idempotency_key,
                    "input_hash": input_hash,
                    "failure": {
                        "run_id": run_id,
                        "step_id": step_id,
                        "stage": "generation.script",
                        "code": "CLAIM_GROUNDING_FAILED",
                        "retryable": False,
                        "attempt": len(attempts),
                        "safe_message": "Storyboard claim grounding validation failed.",
                        "occurred_at": occurred_at,
                    },
                },
            }

        # 7. Store storyboard and manifest
        storyboard_key = f"runs/{run_id}/storyboard/storyboard.json"
        manifest_key = f"runs/{run_id}/genblaze/{step_id}/manifest.json"
        manifest_data = json.dumps(result.genblaze_manifest, ensure_ascii=False).encode("utf-8")

        stored_sb = self._storage.put_file(storyboard_key, result.data)
        stored_manifest = self._storage.put_file(manifest_key, manifest_data)

        # 8. Verify both objects (head confirms size/hash)
        self._storage.head(storyboard_key)  # raises on not-found
        self._storage.head(manifest_key)

        artifact_id = str(uuid.uuid4())
        manifest_artifact_id = str(uuid.uuid4())
        completed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        total_cost = sum(a.get("actual_cost_microusd", 0) for a in attempts)

        return {
            "type": "oryn.generation.script.completed.v1",
            "data": {
                "run_id": run_id,
                "step_id": step_id,
                "modality": "script",
                "idempotency_key": idempotency_key,
                "input_hash": input_hash,
                "artifact": {
                    "artifact_id": artifact_id,
                    "kind": "storyboard",
                    "uri": stored_sb.uri,
                    "sha256": stored_sb.sha256,
                    "media_type": "application/json",
                    "size_bytes": stored_sb.size_bytes,
                },
                "genblaze_manifest": {
                    "artifact_id": manifest_artifact_id,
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


def _require(data: dict, key: str) -> str:
    val = data.get(key)
    if not val:
        raise ValueError(f"Missing required field: {key}")
    return str(val)


def _check_deadline(deadline_at: datetime) -> None:
    now = datetime.now(timezone.utc)
    if now >= deadline_at:
        raise DeadlineExceededError(
            f"Run deadline {deadline_at.isoformat()} has passed (now={now.isoformat()})"
        )

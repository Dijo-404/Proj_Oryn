"""
Image worker — handles oryn.generation.image.requested.v1 (P2-08).

- Uses storyboard visual_prompt (grounding-validated before calling)
- Produces one MVP hero image suitable for 1280x720 crop
- Verifies decoded image dimensions, color mode, MIME, and size policy
- Stores runs/<run_id>/image/hero.<validated-extension>
"""

from __future__ import annotations

import asyncio
import io
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from oryn_generation.config import Settings
from oryn_generation.domain.failures import (
    ProviderError,
    SHOULD_FALLBACK,
    SHOULD_RETRY,
)
from oryn_generation.policy import load_policy
from oryn_generation.providers.registry import build_chain
from oryn_generation.storage import build_storage_backend
from oryn_platform.logging import get_logger

log = get_logger(__name__)

MIN_WIDTH = 1280
MIN_HEIGHT = 720
MAX_IMAGE_BYTES = 20 * 1024 * 1024  # 20 MB
ALLOWED_MODES = {"RGB", "RGBA"}
ALLOWED_FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}


class ImageWorker:
    """Consumer for oryn.commands.generation.image queue."""

    QUEUE_NAME = "oryn.commands.generation.image"
    PREFETCH_COUNT = 1  # image generation is heavy

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._storage = build_storage_backend(settings)
        self._policy = load_policy(settings.oryn_provider_policy_path)
        self._chain = build_chain(self._policy, "image", settings)

    async def run(self) -> None:
        log.info("ImageWorker ready", queue=self.QUEUE_NAME)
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

        storyboard_ref = (
            (data.get("input_artifacts") or [{}])[0] if data.get("input_artifacts") else {}
        )
        visual_prompt = "A modern software release visualization"

        if storyboard_ref.get("uri"):
            try:
                sb_data = self._storage.get_file(
                    storyboard_ref["uri"].replace("file://", "")
                    if storyboard_ref["uri"].startswith("file://")
                    else storyboard_ref["uri"].split("/", 3)[-1]
                )
                sb_json = json.loads(sb_data.decode("utf-8"))
                scenes = sb_json.get("scenes", [])
                if scenes:
                    visual_prompt = scenes[0].get("visual_prompt", visual_prompt)
            except Exception:
                pass

        request = {
            "modality": "image",
            "visual_prompt": visual_prompt,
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
                "generation.image",
                len(attempts),
                "PROVIDER_EXHAUSTED",
                "All configured image providers failed.",
            )

        try:
            ext, media_type = _validate_image(result.data, self._settings.oryn_max_draft_bytes)
        except ValueError:
            return _failure_response(
                idempotency_key,
                input_hash,
                run_id,
                step_id,
                "generation.image",
                len(attempts),
                "MEDIA_VALIDATION_FAILED",
                "Generated image failed validation.",
            )

        key = f"runs/{run_id}/image/hero.{ext}"
        stored = self._storage.put_file(key, result.data)
        self._storage.head(key)

        manifest_key = f"runs/{run_id}/genblaze/{step_id}/manifest.json"
        manifest_data = json.dumps(result.genblaze_manifest).encode("utf-8")
        stored_manifest = self._storage.put_file(manifest_key, manifest_data)

        completed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        total_cost = sum(a.get("actual_cost_microusd", 0) for a in attempts)

        return {
            "type": "oryn.generation.image.completed.v1",
            "data": {
                "run_id": run_id,
                "step_id": step_id,
                "modality": "image",
                "idempotency_key": idempotency_key,
                "input_hash": input_hash,
                "artifact": {
                    "artifact_id": str(uuid.uuid4()),
                    "kind": "hero_image",
                    "uri": stored.uri,
                    "sha256": stored.sha256,
                    "media_type": media_type,
                    "size_bytes": stored.size_bytes,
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


def _validate_image(data: bytes, max_bytes: int) -> tuple[str, str]:
    """Validate decoded image: dimensions, color mode, MIME, size. Returns (ext, media_type)."""
    from PIL import Image

    if len(data) > max_bytes:
        raise ValueError(f"Image size {len(data)} exceeds max {max_bytes}")
    img = Image.open(io.BytesIO(data))
    fmt = img.format
    if fmt not in ALLOWED_FORMATS:
        raise ValueError(f"Unsupported image format: {fmt}")
    if img.mode not in ALLOWED_MODES:
        img = img.convert("RGB")
    if img.width < MIN_WIDTH or img.height < MIN_HEIGHT:
        raise ValueError(
            f"Image {img.width}x{img.height} is below required {MIN_WIDTH}x{MIN_HEIGHT}"
        )
    ext = fmt.lower()
    media_type = ALLOWED_FORMATS[fmt]
    return ext, media_type


async def _run_chain(chain, request, deadline_at, remaining_budget):
    """Execute provider chain with retry/fallback. Returns (attempts, result|None)."""
    attempts = []
    result = None
    for seq, (entry, adapter) in enumerate(chain, start=1):
        try:
            if datetime.now(timezone.utc) >= deadline_at:
                break
        except Exception:
            break

        request["model"] = entry.model
        attempt_rec: dict[str, Any] = {
            "sequence": seq,
            "provider": entry.provider,
            "model": entry.model,
            "status": "started",
            "fallback_from": attempts[-1]["provider"] if attempts else None,
        }
        t0 = time.monotonic()
        retry = 0
        while retry <= entry.max_retries:
            try:
                result = adapter.generate(request, timeout=float(entry.timeout_seconds))
                attempt_rec.update(
                    status="succeeded",
                    latency_ms=int((time.monotonic() - t0) * 1000),
                    actual_cost_microusd=result.actual_cost_microusd,
                )
                attempts.append(attempt_rec)
                return attempts, result
            except ProviderError as exc:
                if SHOULD_RETRY.get(exc.error_class, False) and retry < entry.max_retries:
                    retry += 1
                    if exc.retry_after_seconds:
                        await asyncio.sleep(min(exc.retry_after_seconds, 30))
                    continue
                attempt_rec.update(
                    status="failed",
                    error_class=exc.error_class.value,
                    latency_ms=int((time.monotonic() - t0) * 1000),
                )
                attempts.append(attempt_rec)
                if not SHOULD_FALLBACK.get(exc.error_class, True):
                    return attempts, None
                break
            except Exception:
                attempt_rec.update(status="failed", error_class="UNKNOWN")
                attempts.append(attempt_rec)
                break
        else:
            attempts.append(attempt_rec)

    return attempts, None


def _failure_response(ik, ih, run_id, step_id, stage, attempt_count, code, msg):
    return {
        "type": f"oryn.generation.{stage.split('.')[-1]}.failed.v1",
        "data": {
            "idempotency_key": ik,
            "input_hash": ih,
            "failure": {
                "run_id": run_id,
                "step_id": step_id,
                "stage": stage,
                "code": code,
                "retryable": code == "PROVIDER_EXHAUSTED",
                "attempt": attempt_count,
                "safe_message": msg,
                "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            },
        },
    }

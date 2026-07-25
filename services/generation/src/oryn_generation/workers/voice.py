"""Voice worker — oryn.generation.voice.requested.v1 (P2-08)."""

from __future__ import annotations

import asyncio
import io
import json
import uuid
import wave
from datetime import datetime, timezone
from typing import Any

from oryn_generation.config import Settings
from oryn_generation.policy import load_policy
from oryn_generation.providers.registry import build_chain
from oryn_generation.storage import build_storage_backend
from oryn_generation.workers.image import _run_chain, _failure_response
from oryn_platform.logging import get_logger

log = get_logger(__name__)

MIN_DURATION_SECONDS = 0.5
MAX_DURATION_SECONDS = 120.0
ALLOWED_SAMPLE_RATES = {8000, 11025, 16000, 22050, 44100, 48000}
MAX_AUDIO_BYTES = 50 * 1024 * 1024  # 50 MB


class VoiceWorker:
    QUEUE_NAME = "oryn.commands.generation.voice"
    PREFETCH_COUNT = 3

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._storage = build_storage_backend(settings)
        self._policy = load_policy(settings.oryn_provider_policy_path)
        self._chain = build_chain(self._policy, "voice", settings)

    async def run(self) -> None:
        log.info("VoiceWorker ready", queue=self.QUEUE_NAME)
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

        narration_text = _extract_narration(data, self._storage)

        request = {
            "modality": "voice",
            "narration_text": narration_text,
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
                "generation.voice",
                len(attempts),
                "PROVIDER_EXHAUSTED",
                "All configured voice providers failed.",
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
                "generation.voice",
                len(attempts),
                "MEDIA_VALIDATION_FAILED",
                "Generated audio failed validation.",
            )

        key = f"runs/{run_id}/audio/narration.{ext}"
        stored = self._storage.put_file(key, result.data)
        self._storage.head(key)

        manifest_key = f"runs/{run_id}/genblaze/{step_id}/manifest.json"
        stored_manifest = self._storage.put_file(
            manifest_key, json.dumps(result.genblaze_manifest).encode()
        )

        completed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        total_cost = sum(a.get("actual_cost_microusd", 0) for a in attempts)

        return {
            "type": "oryn.generation.voice.completed.v1",
            "data": {
                "run_id": run_id,
                "step_id": step_id,
                "modality": "voice",
                "idempotency_key": idempotency_key,
                "input_hash": input_hash,
                "artifact": {
                    "artifact_id": str(uuid.uuid4()),
                    "kind": "narration_audio",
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


def _extract_narration(data: dict, storage) -> str:
    """Extract concatenated narration text from the storyboard artifact."""
    artifacts = data.get("input_artifacts") or []
    for ref in artifacts:
        if ref.get("kind") == "storyboard" and ref.get("uri"):
            try:
                uri = ref["uri"]
                key = uri.split("/", 3)[-1] if "b2://" in uri else uri.replace("file://", "")
                sb_data = storage.get_file(key)
                sb_json = json.loads(sb_data.decode("utf-8"))
                scenes = sb_json.get("scenes", [])
                return " ".join(s.get("narration", "") for s in scenes).strip()
            except Exception:
                pass
    return "Generated narration placeholder."


def _validate_audio(data: bytes, max_bytes: int) -> tuple[str, str, int]:
    """Validate audio bytes. Returns (ext, media_type, duration_ms)."""
    if len(data) > max_bytes:
        raise ValueError("Audio too large")

    # Try WAV
    try:
        with wave.open(io.BytesIO(data)) as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            channels = wf.getnchannels()
            if channels not in {1, 2}:
                raise ValueError(f"Unsupported channel count: {channels}")
            duration_s = frames / rate if rate > 0 else 0
            if duration_s < MIN_DURATION_SECONDS:
                raise ValueError(f"Audio duration {duration_s}s too short")
            if duration_s > MAX_DURATION_SECONDS:
                raise ValueError(f"Audio duration {duration_s}s too long")
            if rate not in ALLOWED_SAMPLE_RATES:
                raise ValueError(f"Sample rate {rate} not in allowed set")
            return "wav", "audio/wav", int(duration_s * 1000)
    except Exception as e:
        if "WAV" not in str(e) and "wave" not in str(e).lower():
            raise

    # Try MP3 via soundfile
    try:
        import soundfile as sf

        with sf.SoundFile(io.BytesIO(data)) as f:
            duration_s = f.frames / f.samplerate
            if duration_s < MIN_DURATION_SECONDS or duration_s > MAX_DURATION_SECONDS:
                raise ValueError(f"MP3 duration {duration_s}s out of range")
            return "mp3", "audio/mpeg", int(duration_s * 1000)
    except ImportError:
        pass

    raise ValueError("Could not decode audio as WAV or MP3")

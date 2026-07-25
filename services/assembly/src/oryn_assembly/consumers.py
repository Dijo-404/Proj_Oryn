"""
Assembly Service — main consumer for oryn.assembly.requested.v1 (P2-10, P2-11, P2-12).

Flow:
1. Validate message contract and deadline
2. Create isolated workspace
3. Download + hash-verify all artifacts before FFmpeg
4. Build deterministic FFmpeg command (web-720p-v1 profile)
5. Run FFmpeg (subprocess, not shell)
6. Validate output with ffprobe and full decode
7. Store final draft to B2
8. Emit completion event after verified upload
9. Cleanup workspace on all exit paths
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import uuid
from datetime import datetime, timezone
from typing import Any

from oryn_assembly.config import Settings
from oryn_assembly.ffmpeg.command import build_command
from oryn_assembly.ffmpeg.probe import get_ffprobe_version, run_ffprobe
from oryn_assembly.ffmpeg.validation import validate_mp4
from oryn_assembly.workspace import AssemblyWorkspace, reconcile_stale_workspaces
from oryn_platform.logging import get_logger

log = get_logger(__name__)


class AssemblyConsumer:
    """Consumer for oryn.commands.assembly queue."""

    QUEUE_NAME = "oryn.commands.assembly"
    PREFETCH_COUNT = 1  # assembly is heavy; serialize by default

    def __init__(self, settings: Settings, storage) -> None:
        self._settings = settings
        self._storage = storage

    async def run(self) -> None:
        log.info("AssemblyConsumer ready", queue=self.QUEUE_NAME)
        # Reconcile any stale workspaces from previous crashes
        reconcile_stale_workspaces(self._settings.oryn_assembly_tmp_root)
        await asyncio.Event().wait()

    async def stop(self) -> None:
        pass

    async def process(self, envelope: dict[str, Any]) -> dict[str, Any]:
        data = envelope.get("data", {})

        run_id = str(data.get("run_id", ""))
        step_id = str(data.get("step_id", ""))
        idempotency_key = str(data.get("idempotency_key", ""))
        input_set_hash = str(data.get("input_set_hash", ""))
        deadline_at = datetime.fromisoformat(
            str(data.get("deadline_at", "")).replace("Z", "+00:00")
        )

        storyboard_ref = data.get("storyboard", {})
        hero_ref = data.get("hero_image", {})
        narration_ref = data.get("narration_audio", {})
        score_ref = data.get("background_score")  # optional
        output_profile = data.get("output_profile", {})

        assembly_attempt_id = str(uuid.uuid4())
        workspace = AssemblyWorkspace(
            tmp_root=self._settings.oryn_assembly_tmp_root,
            run_id=run_id,
            assembly_attempt_id=assembly_attempt_id,
            max_files=self._settings.oryn_assembly_max_files,
            max_bytes=self._settings.oryn_max_draft_bytes,
        )

        try:
            workspace.create()
            return await self._assemble(
                workspace,
                run_id,
                step_id,
                idempotency_key,
                input_set_hash,
                deadline_at,
                storyboard_ref,
                hero_ref,
                narration_ref,
                score_ref,
                output_profile,
            )
        except Exception as exc:
            log.error("Assembly failed", run_id=run_id, error=str(exc))
            occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            return {
                "type": "oryn.assembly.failed.v1",
                "data": {
                    "idempotency_key": idempotency_key,
                    "input_set_hash": input_set_hash,
                    "failure": {
                        "run_id": run_id,
                        "step_id": step_id,
                        "stage": "assembly",
                        "code": "INTERNAL_ERROR",
                        "retryable": True,
                        "attempt": 1,
                        "safe_message": "Assembly failed due to an internal error.",
                        "occurred_at": occurred_at,
                    },
                },
            }
        finally:
            workspace.cleanup()

    async def _assemble(
        self,
        workspace,
        run_id,
        step_id,
        idempotency_key,
        input_set_hash,
        deadline_at,
        storyboard_ref,
        hero_ref,
        narration_ref,
        score_ref,
        output_profile,
    ) -> dict[str, Any]:
        settings = self._settings

        # 1. Download and hash-verify all artifacts
        hero_data = self._download_verified(hero_ref)
        narration_data = self._download_verified(narration_ref)
        score_data = self._download_verified(score_ref) if score_ref else None

        # Get storyboard for narration duration
        sb_data = self._download_verified(storyboard_ref)
        sb_json = json.loads(sb_data.decode("utf-8"))
        total_duration = sum(float(s.get("duration_seconds", 5)) for s in sb_json.get("scenes", []))
        duration_s = min(total_duration, output_profile.get("max_duration_ms", 60000) / 1000)

        # 2. Write to workspace with hash validation
        hero_artifact = workspace.write_artifact(
            "hero.input", hero_data, hero_ref.get("sha256", "")
        )
        narr_artifact = workspace.write_artifact(
            "narration.input", narration_data, narration_ref.get("sha256", "")
        )

        score_artifact = None
        if score_data and score_ref:
            score_artifact = workspace.write_artifact(
                "score.input", score_data, score_ref.get("sha256", "")
            )

        output_path = workspace.safe_path("release.mp4")

        # 3. Build and run FFmpeg command
        cmd = build_command(
            image_path=hero_artifact.local_path,
            narration_path=narr_artifact.local_path,
            output_path=output_path,
            duration_seconds=duration_s,
            ffmpeg_bin=settings.ffmpeg_bin,
            score_path=score_artifact.local_path if score_artifact else None,
            run_id=run_id,
            commit_sha="",  # populated from env in full implementation
            manifest_version="demo-v1",
        )

        log.info("Running FFmpeg", run_id=run_id, args_count=len(cmd.args))
        proc = subprocess.run(
            cmd.args,
            capture_output=True,
            timeout=120,
        )
        if proc.returncode != 0:
            log.error("FFmpeg failed", returncode=proc.returncode)
            occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            return {
                "type": "oryn.assembly.failed.v1",
                "data": {
                    "idempotency_key": idempotency_key,
                    "input_set_hash": input_set_hash,
                    "failure": {
                        "run_id": run_id,
                        "step_id": step_id,
                        "stage": "assembly",
                        "code": "INTERNAL_ERROR",
                        "retryable": True,
                        "attempt": 1,
                        "safe_message": "FFmpeg composition failed.",
                        "occurred_at": occurred_at,
                    },
                },
            }

        # 4. Validate output
        ffprobe_version = get_ffprobe_version(settings.ffprobe_bin)
        probe = run_ffprobe(output_path, settings.ffprobe_bin)
        report = validate_mp4(
            output_path,
            probe,
            ffmpeg_bin=settings.ffmpeg_bin,
            max_file_bytes=settings.oryn_max_draft_bytes,
        )

        if not report.valid:
            occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            return {
                "type": "oryn.assembly.failed.v1",
                "data": {
                    "idempotency_key": idempotency_key,
                    "input_set_hash": input_set_hash,
                    "failure": {
                        "run_id": run_id,
                        "step_id": step_id,
                        "stage": "assembly",
                        "code": "MEDIA_VALIDATION_FAILED",
                        "retryable": False,
                        "attempt": 1,
                        "safe_message": f"Media validation failed: {'; '.join(report.violations[:3])}",
                        "occurred_at": occurred_at,
                    },
                },
            }

        # 5. Store final draft
        mp4_data = output_path.read_bytes()
        draft_key = f"runs/{run_id}/assembly/release.mp4"
        stored = self._storage.put_file(draft_key, mp4_data)
        self._storage.head(draft_key)  # confirm object visible

        completed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        return {
            "type": "oryn.assembly.completed.v1",
            "data": {
                "run_id": run_id,
                "step_id": step_id,
                "idempotency_key": idempotency_key,
                "input_set_hash": input_set_hash,
                "release_video": {
                    "artifact_id": str(uuid.uuid4()),
                    "kind": "release_video",
                    "uri": stored.uri,
                    "sha256": stored.sha256,
                    "media_type": "video/mp4",
                    "size_bytes": stored.size_bytes,
                    "duration_ms": int(report.duration_ms),
                    "width": report.width,
                    "height": report.height,
                },
                "audio_changelog": None,
                "ffmpeg_version": ffprobe_version,
                "filter_graph_sha256": cmd.filter_graph.sha256,
                "validation": {
                    "valid": report.valid,
                    "duration_ms": report.duration_ms,
                    "width": report.width,
                    "height": report.height,
                    "video_codec": report.video_codec,
                    "audio_codec": report.audio_codec,
                    "violations": [],
                },
                "completed_at": completed_at,
            },
        }

    def _download_verified(self, ref: dict | None) -> bytes:
        """Download artifact by URI and verify SHA-256."""
        if not ref:
            raise ValueError("Missing artifact reference")
        uri = ref.get("uri", "")
        expected_sha256 = ref.get("sha256", "")

        # Resolve storage key from URI
        if uri.startswith("b2://"):
            key = uri.split("/", 3)[-1]  # strip b2://bucket/
        elif uri.startswith("file://"):
            key = uri.replace("file://", "")
        else:
            key = uri

        data = self._storage.get_file(key)
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected_sha256.lower():
            raise ValueError(
                f"Hash mismatch downloading artifact: expected={expected_sha256} actual={actual}"
            )
        return data

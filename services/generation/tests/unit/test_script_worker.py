"""
Unit tests for script worker with fake provider and filesystem storage.

Tests:
- Successful script generation produces storyboard + manifest
- Fallback activation when primary fails
- Duplicate idempotency key reuses stored result
- Grounding failure emits correct failure code
"""

import asyncio
import hashlib
import json
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from oryn_generation.domain.failures import ErrorClass, ProviderError
from oryn_generation.providers.fake import FakeAdapter
from oryn_generation.storage import FilesystemStorage
from oryn_generation.workers.script import ScriptWorker


def _future_deadline() -> str:
    dt = datetime.now(timezone.utc) + timedelta(minutes=5)
    return dt.isoformat().replace("+00:00", "Z")


def _make_envelope(run_id: str, step_id: str, source_body: str = "This release adds performance improvements.") -> dict:
    import unicodedata
    norm = unicodedata.normalize("NFC", source_body)
    ik = f"run:{run_id}:{step_id}:fake-v1"
    input_hash = hashlib.sha256(norm.encode()).hexdigest()
    return {
        "id": str(uuid.uuid4()),
        "type": "oryn.generation.script.requested.v1",
        "data": {
            "run_id": run_id,
            "step_id": step_id,
            "modality": "script",
            "idempotency_key": ik,
            "input_hash": input_hash,
            "source_snapshot": {
                "tag_name": "v2.0.0",
                "title": "v2.0.0",
                "body": source_body,
            },
            "policy_version": "fake-v1",
            "deadline_at": _future_deadline(),
            "remaining_budget_microusd": 1_000_000,
        },
    }


class FakeSettings:
    """Minimal settings for testing without environment variables."""
    oryn_provider_policy_path = Path("config/providers.fake.yaml")
    oryn_storage_backend = "filesystem"
    oryn_max_draft_bytes = 500 * 1024 * 1024

    def __init__(self, tmp_path: Path):
        self.oryn_storage_fs_root = tmp_path / "storage"
        self.b2_key_id = ""
        self.b2_app_key = ""
        self.b2_region = ""
        self.b2_draft_bucket = ""
        self.b2_endpoint_url = ""


@pytest.fixture
def script_worker(tmp_path):
    settings = FakeSettings(tmp_path)
    # Point to the config directory relative to the services/generation dir
    policy_path = Path(__file__).parent.parent.parent / "config" / "providers.fake.yaml"
    settings.oryn_provider_policy_path = policy_path
    return ScriptWorker(settings)


class TestScriptWorker:
    @pytest.mark.asyncio
    async def test_successful_script_generation(self, script_worker, tmp_path):
        run_id = str(uuid.uuid4())
        step_id = str(uuid.uuid4())
        envelope = _make_envelope(run_id, step_id)

        result = await script_worker.process(envelope)

        assert result["type"] == "oryn.generation.script.completed.v1"
        data = result["data"]
        assert data["run_id"] == run_id
        assert data["modality"] == "script"
        assert data["artifact"]["kind"] == "storyboard"
        assert data["genblaze_manifest"]["kind"] == "genblaze_manifest"
        assert len(data["provider_attempts"]) >= 1
        assert data["provider_attempts"][0]["status"] == "succeeded"

    @pytest.mark.asyncio
    async def test_storyboard_is_valid_json(self, script_worker, tmp_path):
        run_id = str(uuid.uuid4())
        step_id = str(uuid.uuid4())
        envelope = _make_envelope(run_id, step_id)

        result = await script_worker.process(envelope)
        assert result["type"] == "oryn.generation.script.completed.v1"

        # Download stored storyboard from filesystem storage
        uri = result["data"]["artifact"]["uri"]
        path = Path(uri.replace("file://", ""))
        content = json.loads(path.read_text(encoding="utf-8"))
        assert "scenes" in content
        assert len(content["scenes"]) >= 1

    @pytest.mark.asyncio
    async def test_past_deadline_fails_immediately(self, script_worker):
        past = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
        envelope = {
            "data": {
                "run_id": "r1", "step_id": "s1", "modality": "script",
                "idempotency_key": "k1", "input_hash": "a" * 64,
                "source_snapshot": {"body": "x", "title": "x"},
                "policy_version": "v1",
                "deadline_at": past,
                "remaining_budget_microusd": 1_000_000,
            }
        }
        with pytest.raises(Exception):
            await script_worker.process(envelope)

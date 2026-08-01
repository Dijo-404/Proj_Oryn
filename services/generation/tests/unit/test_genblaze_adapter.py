import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

import pytest
from oryn_generation.domain.failures import ErrorClass, ProviderError
from oryn_generation.domain.grounding import validate_grounding
from oryn_generation.domain.storyboard import storyboard_from_dict
from oryn_generation.policy import load_policy
from oryn_generation.providers.genblaze import GenblazeAdapter, _MediaOutput


def test_pinned_genblaze_sdk_surface_is_importable():
    from genblaze_core import Modality, Pipeline
    from genblaze_gmicloud import GMICloudAudioProvider, GMICloudImageProvider, chat
    from genblaze_s3 import S3StorageBackend

    assert version("genblaze-core") == "0.3.8"
    assert version("genblaze-gmicloud") == "0.3.5"
    assert version("genblaze-s3") == "0.3.6"
    assert Pipeline and Modality and GMICloudImageProvider and GMICloudAudioProvider
    assert callable(chat) and callable(S3StorageBackend.for_backblaze)


def test_demo_policy_contains_real_genblaze_models():
    policy_path = Path(__file__).parents[2] / "config" / "providers.demo.yaml"
    text = policy_path.read_text(encoding="utf-8")
    policy = load_policy(policy_path)

    assert "FILL_IN" not in text
    assert policy.chains["script"][0].model == "deepseek-ai/DeepSeek-V3"
    assert policy.chains["image"][0].model == "seedream-5.0-lite"
    assert policy.chains["voice"][0].model == "elevenlabs-tts-v3"


def test_script_generation_normalizes_and_grounds_model_output():
    def chat_runner(**_kwargs):
        return SimpleNamespace(
            text=json.dumps(
                {
                    "title": "Oryn v2",
                    "summary": "A grounded release summary.",
                    "scenes": [
                        {
                            "narration": "This release improves export reliability.",
                            "visual_prompt": "A reliable media export dashboard in a cinematic frame.",
                        }
                    ],
                }
            ),
            model="deepseek-ai/DeepSeek-V3",
            tokens_in=100,
            tokens_out=50,
            finish_reason="stop",
        )

    source = {
        "title": "v2.0.0",
        "body": "This release improves export reliability and adds retry diagnostics.",
    }
    adapter = GenblazeAdapter("secret", "script", chat_runner=chat_runner)
    result = adapter.generate(
        {
            "model": "deepseek-ai/DeepSeek-V3",
            "source_snapshot": source,
            "input_hash": "a" * 64,
        },
        timeout=30,
    )

    payload = json.loads(result.data)
    storyboard = storyboard_from_dict(payload)
    assert validate_grounding(storyboard, source).success
    assert len(payload["scenes"]) == 2
    assert result.genblaze_manifest["integration"] == "genblaze-gmicloud.chat"
    assert (
        result.genblaze_manifest["output_sha256"]
        == hashlib.sha256(result.data).hexdigest()
    )


def test_media_generation_returns_normalized_genblaze_result():
    def media_runner(modality, model, prompt, timeout, api_key):
        assert (modality, model, timeout, api_key) == (
            "image",
            "seedream-5.0-lite",
            120,
            "secret",
        )
        assert prompt == "A release dashboard"
        return _MediaOutput(
            provider="gmicloud-image",
            model=model,
            data=b"image-bytes",
            media_type="image/png",
            cost_usd=0.0125,
            latency_ms=42,
            manifest={"canonical_hash": "abc", "run": {}},
        )

    adapter = GenblazeAdapter("secret", "image", media_runner=media_runner)
    result = adapter.generate(
        {"model": "seedream-5.0-lite", "visual_prompt": "A release dashboard"},
        timeout=120,
    )

    assert result.provider == "gmicloud-image"
    assert result.actual_cost_microusd == 12_500
    assert result.genblaze_manifest["canonical_hash"] == "abc"


def test_missing_gmi_key_is_classified_as_auth():
    adapter = GenblazeAdapter("", "image")
    with pytest.raises(ProviderError) as raised:
        adapter.generate({"model": "seedream-5.0-lite"}, timeout=10)
    assert raised.value.error_class == ErrorClass.AUTH

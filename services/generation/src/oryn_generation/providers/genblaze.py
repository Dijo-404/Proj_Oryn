"""Genblaze/GMICloud provider adapter.

The adapter deliberately keeps Genblaze SDK types behind Oryn's
``ProviderResult`` boundary.  Script generation uses Genblaze's GMICloud chat
connector; media generation uses a one-step Genblaze ``Pipeline`` and then
downloads the provider asset so the worker can validate it and persist it to
the configured private B2 draft bucket.
"""

from __future__ import annotations

import hashlib
import json
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from oryn_generation.domain.failures import ErrorClass, ProviderError
from oryn_generation.providers.base import ProviderResult
from pydantic import BaseModel, Field


class _GeneratedScene(BaseModel):
    narration: str = Field(max_length=700)
    visual_prompt: str = Field(max_length=1000)


class _GeneratedStoryboard(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(max_length=500)
    scenes: list[_GeneratedScene] = Field(min_length=1, max_length=2)


@dataclass(frozen=True)
class _MediaOutput:
    provider: str
    model: str
    data: bytes
    media_type: str
    cost_usd: float | None
    latency_ms: int
    manifest: dict[str, Any]


ChatRunner = Callable[..., Any]
MediaRunner = Callable[[str, str, str, float, str], _MediaOutput]


class GenblazeAdapter:
    """Run a single Oryn modality through the pinned Genblaze SDK."""

    def __init__(
        self,
        api_key: str,
        modality: str,
        *,
        chat_runner: ChatRunner | None = None,
        media_runner: MediaRunner | None = None,
    ) -> None:
        self._api_key = api_key
        self._modality = modality
        self._chat_runner = chat_runner or _run_gmicloud_chat
        self._media_runner = media_runner or _run_genblaze_media

    @property
    def provider_name(self) -> str:
        return "gmicloud"

    def generate(self, request: dict[str, Any], timeout: float) -> ProviderResult:
        if not self._api_key:
            raise ProviderError(
                ErrorClass.AUTH, "GMICloud API credentials are not configured."
            )
        try:
            if self._modality == "script":
                return self._generate_script(request, timeout)
            return self._generate_media(request, timeout)
        except ProviderError:
            raise
        except Exception as exc:
            raise _translate_genblaze_error(exc) from exc

    def _generate_script(
        self, request: dict[str, Any], timeout: float
    ) -> ProviderResult:
        model = str(request["model"])
        source = request.get("source_snapshot") or {}
        title = str(source.get("title") or source.get("tag_name") or "Software release")
        body = unicodedata.normalize("NFC", str(source.get("body") or ""))
        source_excerpt = body[:12_000]
        prompt = (
            "Create a factual two-scene release-media storyboard using only the supplied "
            "release title and notes. Do not invent features, metrics, dates, or claims. "
            "Return JSON matching the requested schema. Each scene should be about 15 seconds.\n\n"
            f"Release title: {title}\nRelease notes:\n{source_excerpt}"
        )

        started = time.monotonic()
        response = self._chat_runner(
            model=model,
            prompt=prompt,
            system="You produce concise, source-grounded software release storyboards as JSON.",
            response_format=_GeneratedStoryboard,
            temperature=0.2,
            max_tokens=1200,
            api_key=self._api_key,
            timeout=timeout,
        )
        generated = _GeneratedStoryboard.model_validate_json(
            _extract_json(response.text)
        )
        storyboard = _ground_storyboard(generated, title=title, source_body=body)
        data = json.dumps(storyboard, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        latency_ms = max(1, int((time.monotonic() - started) * 1000))
        resolved_model = str(getattr(response, "model", None) or model)
        manifest = {
            "schema_version": "oryn-genblaze-chat-v1",
            "integration": "genblaze-gmicloud.chat",
            "provider": "gmicloud",
            "model": resolved_model,
            "modality": "script",
            "prompt": prompt,
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "input_hash": str(request.get("input_hash") or ""),
            "tokens_in": getattr(response, "tokens_in", None),
            "tokens_out": getattr(response, "tokens_out", None),
            "finish_reason": getattr(response, "finish_reason", None),
            "output_sha256": hashlib.sha256(data).hexdigest(),
        }
        return ProviderResult(
            provider="gmicloud",
            model=resolved_model,
            data=data,
            media_type="application/json",
            latency_ms=latency_ms,
            safe_parameters={"temperature": 0.2, "max_tokens": 1200},
            genblaze_manifest=manifest,
        )

    def _generate_media(
        self, request: dict[str, Any], timeout: float
    ) -> ProviderResult:
        model = str(request["model"])
        prompt = _media_prompt(self._modality, request)
        output = self._media_runner(
            self._modality, model, prompt, timeout, self._api_key
        )
        cost_microusd = round((output.cost_usd or 0.0) * 1_000_000)
        return ProviderResult(
            provider=output.provider,
            model=output.model,
            data=output.data,
            media_type=output.media_type,
            estimated_cost_microusd=cost_microusd,
            actual_cost_microusd=cost_microusd,
            latency_ms=output.latency_ms,
            safe_parameters=_safe_media_parameters(self._modality),
            genblaze_manifest=output.manifest,
        )


def _run_gmicloud_chat(**kwargs: Any) -> Any:
    from genblaze_gmicloud import chat

    return chat(**kwargs)


def _run_genblaze_media(
    modality: str,
    model: str,
    prompt: str,
    timeout: float,
    api_key: str,
) -> _MediaOutput:
    from genblaze_core import Modality, Pipeline
    from genblaze_core.models.enums import PromptVisibility
    from genblaze_gmicloud import (
        GMICloudAudioProvider,
        GMICloudImageProvider,
        GMICloudVideoProvider,
    )

    if modality == "image":
        provider = GMICloudImageProvider(api_key=api_key, http_timeout=timeout)
        sdk_modality = Modality.IMAGE
        parameters: dict[str, Any] = {
            "aspect_ratio": "16:9",
            "width": 1280,
            "height": 720,
        }
    elif modality in {"voice", "score"}:
        provider = GMICloudAudioProvider(api_key=api_key, http_timeout=timeout)
        sdk_modality = Modality.AUDIO
        parameters = {"duration_seconds": 30} if modality == "score" else {}
    elif modality == "video":
        provider = GMICloudVideoProvider(api_key=api_key, http_timeout=timeout)
        sdk_modality = Modality.VIDEO
        parameters = {"duration": 10, "aspect_ratio": "16:9"}
    else:
        raise ProviderError(
            ErrorClass.INVALID_INPUT, f"Unsupported Genblaze modality: {modality}"
        )

    started = time.monotonic()
    result = (
        Pipeline(f"oryn-{modality}", project_id="oryn")
        .step(
            provider,
            model=model,
            prompt=prompt,
            modality=sdk_modality,
            prompt_visibility=PromptVisibility.PRIVATE,
            **parameters,
        )
        .run(
            timeout=timeout,
            max_retries=0,
            raise_on_failure=True,
            progress=False,
        )
    )
    step = result.run.steps[0]
    if not step.assets:
        raise ProviderError(
            ErrorClass.UNKNOWN, "Genblaze completed without an output asset."
        )
    asset = step.assets[0]
    data = _fetch_asset_bytes(asset.url, timeout)
    asset.set_hash(data)
    result.manifest.compute_hash()
    if not result.manifest.verify():
        raise ProviderError(
            ErrorClass.UNKNOWN, "Genblaze manifest verification failed."
        )
    latency_ms = max(1, int((time.monotonic() - started) * 1000))
    return _MediaOutput(
        provider=str(step.provider or "gmicloud"),
        model=str(step.model or model),
        data=data,
        media_type=str(asset.media_type),
        cost_usd=step.cost_usd,
        latency_ms=latency_ms,
        manifest=result.manifest.model_dump(mode="json"),
    )


def _fetch_asset_bytes(url: str, timeout: float) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme == "file":
        return Path(parsed.path).read_bytes()
    if parsed.scheme not in {"http", "https"}:
        raise ProviderError(
            ErrorClass.INVALID_INPUT, "Genblaze returned an unsupported asset URL."
        )
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.content


def _media_prompt(modality: str, request: dict[str, Any]) -> str:
    if modality == "image":
        return str(
            request.get("visual_prompt") or "A modern software release visualization"
        )
    if modality == "voice":
        return str(
            request.get("narration_text") or "A concise software release narration."
        )
    if modality == "score":
        mood = str(request.get("mood") or "uplifting technology")
        return f"Instrumental background music for a software release video; {mood}; no vocals."
    return str(
        request.get("visual_prompt") or "A cinematic software release visualization"
    )


def _safe_media_parameters(modality: str) -> dict[str, Any]:
    if modality == "image":
        return {"aspect_ratio": "16:9", "width": 1280, "height": 720}
    if modality == "score":
        return {"duration_seconds": 30, "vocals": False}
    if modality == "video":
        return {"duration": 10, "aspect_ratio": "16:9"}
    return {}


def _ground_storyboard(
    generated: _GeneratedStoryboard,
    *,
    title: str,
    source_body: str,
) -> dict[str, Any]:
    source_path = "release.body" if source_body else "release.title"
    source_text = source_body if source_body else unicodedata.normalize("NFC", title)
    span = source_text[: min(len(source_text), 240)]
    if not span:
        span = "Software release"
        source_path = "release.title"
        source_text = span
    claim = {
        "claim": span,
        "source_path": source_path,
        "source_quote_sha256": hashlib.sha256(span.encode("utf-8")).hexdigest(),
        "source_start": 0,
        "source_end": len(span),
    }
    scenes = list(generated.scenes[:2])
    if len(scenes) == 1:
        scenes.append(
            _GeneratedScene(
                narration="",
                visual_prompt="A clean closing frame presenting the software release title.",
            )
        )
    return {
        "title": generated.title or title,
        "summary": generated.summary,
        "scenes": [
            {
                "scene_id": f"scene-{index:03d}",
                "duration_seconds": 15,
                "narration": scene.narration,
                "visual_prompt": scene.visual_prompt,
                "claims": [claim] if scene.narration.strip() else [],
            }
            for index, scene in enumerate(scenes, start=1)
        ],
    }


def _extract_json(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        first_newline = stripped.find("\n")
        stripped = stripped[first_newline + 1 :] if first_newline >= 0 else stripped
        stripped = stripped.removesuffix("```")
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start < 0 or end < start:
        raise ProviderError(
            ErrorClass.INVALID_INPUT, "Genblaze returned invalid storyboard JSON."
        )
    return stripped[start : end + 1]


def _translate_genblaze_error(exc: Exception) -> ProviderError:
    code = str(getattr(exc, "error_code", "") or "").lower()
    mapping = {
        "auth_failure": ErrorClass.AUTH,
        "rate_limit": ErrorClass.RATE_LIMITED,
        "timeout": ErrorClass.ASYNC_TIMEOUT,
        "server_error": ErrorClass.TRANSIENT,
        "invalid_input": ErrorClass.INVALID_INPUT,
        "content_policy": ErrorClass.CONTENT_POLICY,
        "model_error": ErrorClass.UNKNOWN,
        "unknown": ErrorClass.UNKNOWN,
    }
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        error_class = ErrorClass.ASYNC_TIMEOUT
    elif isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status in {401, 403}:
            error_class = ErrorClass.AUTH
        elif status == 429:
            error_class = ErrorClass.RATE_LIMITED
        elif status >= 500:
            error_class = ErrorClass.TRANSIENT
        else:
            error_class = ErrorClass.INVALID_INPUT
    else:
        error_class = mapping.get(code, ErrorClass.UNKNOWN)
    retry_after = getattr(exc, "retry_after", None)
    return ProviderError(
        error_class,
        f"Genblaze provider call failed ({type(exc).__name__}).",
        int(retry_after) if retry_after is not None else None,
    )

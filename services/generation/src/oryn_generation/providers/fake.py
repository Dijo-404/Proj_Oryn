"""
Deterministic fake provider adapter.

Returns fixture-based, reproducible outputs for every modality.
Used in unit tests and local development without real API credentials.

The fake adapter NEVER makes network calls.
"""

from __future__ import annotations

import hashlib
import io
import json
import struct
import time
import wave
from typing import Any

from oryn_generation.providers.base import ProviderResult

# Cost constants for fake usage tracking (1 microdollar = $0.000001)
FAKE_COST_MICROUSD = 100  # $0.0001 per fake call


class FakeAdapter:
    """Deterministic fake provider — all modalities."""

    @property
    def provider_name(self) -> str:
        return "fake"

    def generate(self, request: dict[str, Any], timeout: float) -> ProviderResult:
        modality = request.get("modality", "script")
        t0 = time.monotonic()

        if modality == "script":
            data, media_type = self._fake_script(request)
        elif modality == "image":
            data, media_type = self._fake_image(request)
        elif modality == "voice":
            data, media_type = self._fake_voice(request)
        elif modality == "score":
            data, media_type = self._fake_score(request)
        elif modality == "video":
            data, media_type = self._fake_video(request)
        else:
            raise ValueError(f"Unknown modality: {modality}")

        latency_ms = int((time.monotonic() - t0) * 1000)
        model = request.get("model", f"fake-{modality}-v1")

        manifest = {
            "provider": "fake",
            "model": model,
            "modality": modality,
            "input_hash": request.get("input_hash", ""),
        }

        return ProviderResult(
            provider="fake",
            model=model,
            data=data,
            media_type=media_type,
            estimated_cost_microusd=FAKE_COST_MICROUSD,
            actual_cost_microusd=FAKE_COST_MICROUSD,
            latency_ms=max(latency_ms, 1),
            safe_parameters={"mode": "fake"},
            genblaze_manifest=manifest,
        )

    # ------------------------------------------------------------------
    # Modality fakes
    # ------------------------------------------------------------------

    def _fake_script(self, request: dict) -> tuple[bytes, str]:
        """Return a valid minimal storyboard JSON."""
        source = request.get("source_snapshot", {})
        title = source.get("tag_name", "v1.0.0")
        body = source.get("body", "Release notes placeholder.")

        # Normalize body the same way grounding would
        import unicodedata
        norm_body = unicodedata.normalize("NFC", body)

        # Use a span from the body for the claim
        span = norm_body[:min(len(norm_body), 30)] if norm_body else "placeholder"
        span_end = len(span)
        span_hash = hashlib.sha256(span.encode("utf-8")).hexdigest()

        storyboard = {
            "title": title,
            "summary": f"Auto-generated release summary for {title}.",
            "scenes": [
                {
                    "scene_id": "scene-001",
                    "duration_seconds": 30,
                    "narration": f"Introducing {title}. {span}",
                    "visual_prompt": f"A clean, modern interface showing the new {title} release.",
                    "claims": [
                        {
                            "claim": span,
                            "source_path": "release.body",
                            "source_quote_sha256": span_hash,
                            "source_start": 0,
                            "source_end": span_end,
                        }
                    ],
                },
                {
                    "scene_id": "scene-002",
                    "duration_seconds": 15,
                    "narration": "Thank you for using our software.",
                    "visual_prompt": "A cheerful outro screen with the software logo.",
                    "claims": [],
                },
            ],
        }
        return json.dumps(storyboard, ensure_ascii=False).encode("utf-8"), "application/json"

    def _fake_image(self, request: dict) -> tuple[bytes, str]:
        """Return a valid 1280×720 PNG image (programmatically generated)."""
        return _generate_png(1280, 720), "image/png"

    def _fake_voice(self, request: dict) -> tuple[bytes, str]:
        """Return a valid 3-second mono WAV (440 Hz sine wave)."""
        return _generate_wav(frequency=440, duration_seconds=3), "audio/wav"

    def _fake_score(self, request: dict) -> tuple[bytes, str]:
        """Return a valid 3-second mono WAV (220 Hz sine wave for score)."""
        return _generate_wav(frequency=220, duration_seconds=3), "audio/wav"

    def _fake_video(self, request: dict) -> tuple[bytes, str]:
        """Return minimal fake bytes (video worker is disabled in MVP)."""
        return b"FAKE_VIDEO_PLACEHOLDER", "video/mp4"


# ---------------------------------------------------------------------------
# Signal generation helpers
# ---------------------------------------------------------------------------

import math


def _generate_wav(frequency: float, duration_seconds: float, sample_rate: int = 44100) -> bytes:
    """Generate a PCM WAV file with a sine wave."""
    num_samples = int(sample_rate * duration_seconds)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            sample = int(32767 * math.sin(2 * math.pi * frequency * i / sample_rate))
            frames += struct.pack("<h", sample)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _generate_png(width: int, height: int) -> bytes:
    """
    Generate a minimal valid PNG image using pure Python (no Pillow needed for fake).
    Actually uses Pillow for correctness — generates a gradient image.
    """
    try:
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (width, height))
        draw = ImageDraw.Draw(img)
        # Simple gradient: blue to teal
        for x in range(width):
            r = int(30 + (x / width) * 50)
            g = int(100 + (x / width) * 80)
            b = int(200 - (x / width) * 50)
            draw.line([(x, 0), (x, height)], fill=(r, g, b))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except ImportError:
        # Fallback: 1x1 PNG if Pillow not available
        return _minimal_png()


def _minimal_png() -> bytes:
    """Return a 1×1 transparent PNG (fallback if Pillow not installed)."""
    import zlib
    import struct as s

    def chunk(name: bytes, data: bytes) -> bytes:
        c = name + data
        return s.pack(">I", len(data)) + c + s.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    ihdr = s.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xFF\xFF\xFF")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")

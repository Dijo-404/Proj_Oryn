"""
Script to generate all test media fixtures.

Run once to create the fixtures. All fixtures are programmatically generated
— no copyrighted or credential-bound content.

Usage:
    cd Proj_Oryn
    python tests/fixtures/media/generate_fixtures.py
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import struct
import sys
import unicodedata
import wave
from pathlib import Path


FIXTURES_DIR = Path(__file__).parent


def generate_png_1280x720() -> bytes:
    """Generate a 1280x720 PNG with a gradient (blue to teal)."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (1280, 720))
    draw = ImageDraw.Draw(img)
    for x in range(1280):
        r = int(20 + (x / 1280) * 60)
        g = int(80 + (x / 1280) * 100)
        b = int(180 - (x / 1280) * 60)
        draw.line([(x, 0), (x, 720)], fill=(r, g, b))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_wav(frequency: float, duration_s: float, sample_rate: int = 44100) -> bytes:
    """Generate a mono 16-bit WAV with a sine wave."""
    n = int(sample_rate * duration_s)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n):
            sample = int(32767 * math.sin(2 * math.pi * frequency * i / sample_rate))
            frames += struct.pack("<h", sample)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def compute_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generate_valid_storyboard() -> dict:
    """Generate a valid storyboard with grounded claims."""
    source_body = "This release adds performance improvements and bug fixes for version 2.0."
    norm_body = unicodedata.normalize("NFC", source_body)

    # Claim spans the first 30 characters
    span = norm_body[:30]
    span_hash = compute_sha256(span)

    return {
        "title": "v2.0.0",
        "summary": "Version 2.0 brings performance improvements and bug fixes.",
        "scenes": [
            {
                "scene_id": "scene-001",
                "duration_seconds": 30,
                "narration": f"Welcome to v2.0.0. {span}",
                "visual_prompt": "A modern dashboard showing improved performance metrics.",
                "claims": [
                    {
                        "claim": span,
                        "source_path": "release.body",
                        "source_quote_sha256": span_hash,
                        "source_start": 0,
                        "source_end": 30,
                    }
                ],
            },
            {
                "scene_id": "scene-002",
                "duration_seconds": 15,
                "narration": "Thank you for upgrading.",
                "visual_prompt": "A clean outro screen with a software logo.",
                "claims": [],
            },
        ],
    }


def generate_invalid_storyboard() -> dict:
    """Generate a storyboard with wrong claim hash (grounding will fail)."""
    sb = generate_valid_storyboard()
    # Corrupt the hash
    sb["scenes"][0]["claims"][0]["source_quote_sha256"] = "a" * 64
    return sb


def generate_ffprobe_assertions() -> dict:
    """Expected ffprobe field values for the assembled output MP4."""
    return {
        "width": 1280,
        "height": 720,
        "video_codec": "h264",
        "audio_codec": "aac",
        "pixel_format": "yuv420p",
        "max_duration_ms": 60250,
        "min_duration_ms": 1,
        "container_must_contain": "mp4",
    }


def main():
    source_dir = FIXTURES_DIR / "source"
    expected_dir = FIXTURES_DIR / "expected"
    source_dir.mkdir(parents=True, exist_ok=True)
    expected_dir.mkdir(parents=True, exist_ok=True)

    import sys
    sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None
    print("Generating fixtures...")

    # 1. Hero image
    try:
        png_data = generate_png_1280x720()
        (source_dir / "test_hero_1280x720.png").write_bytes(png_data)
        print(f"  ✓ test_hero_1280x720.png ({len(png_data):,} bytes)")
    except ImportError:
        print("  ⚠ Pillow not installed; skipping PNG generation")

    # 2. Narration WAV (3s, 440 Hz)
    narr_data = generate_wav(440, 3.0)
    (source_dir / "narration.wav").write_bytes(narr_data)
    print(f"  ✓ narration.wav ({len(narr_data):,} bytes)")

    # 3. Score WAV (3s, 220 Hz)
    score_data = generate_wav(220, 3.0)
    (source_dir / "score.wav").write_bytes(score_data)
    print(f"  ✓ score.wav ({len(score_data):,} bytes)")

    # 4. Valid storyboard
    valid_sb = generate_valid_storyboard()
    (source_dir / "storyboard_valid.json").write_text(
        json.dumps(valid_sb, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("  ✓ storyboard_valid.json")

    # 5. Invalid storyboard
    invalid_sb = generate_invalid_storyboard()
    (source_dir / "storyboard_invalid.json").write_text(
        json.dumps(invalid_sb, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("  ✓ storyboard_invalid.json")

    # 6. FFprobe assertions
    assertions = generate_ffprobe_assertions()
    (expected_dir / "ffprobe_assertions.json").write_text(
        json.dumps(assertions, indent=2), encoding="utf-8"
    )
    print("  ✓ ffprobe_assertions.json")

    print("\nAll fixtures generated.")


if __name__ == "__main__":
    main()

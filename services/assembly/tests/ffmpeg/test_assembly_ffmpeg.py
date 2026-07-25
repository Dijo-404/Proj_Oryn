"""
FFmpeg integration tests using real fixtures.

Tests:
- Fixture image + narration produces a playable MP4
- Optional score path produces valid MP4
- Output matches web-720p-v1 profile and duration rules
- Full decode succeeds
- Temporary workspace is empty afterward

Requires: ffmpeg and ffprobe installed on PATH.
Run: pytest -m ffmpeg
"""

import hashlib
import io
import json
import math
import struct
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from oryn_assembly.ffmpeg.command import build_command
from oryn_assembly.ffmpeg.probe import run_ffprobe, full_decode_check
from oryn_assembly.ffmpeg.validation import validate_mp4
from oryn_assembly.workspace import AssemblyWorkspace


FIXTURE_DIR = Path(__file__).parent.parent.parent.parent / "tests" / "fixtures" / "media" / "source"
ASSERTIONS_FILE = Path(__file__).parent.parent.parent.parent / "tests" / "fixtures" / "media" / "expected" / "ffprobe_assertions.json"


def _has_ffmpeg() -> bool:
    try:
        result = subprocess.run(["ffmpeg", "-version"], capture_output=True, timeout=5)
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


pytestmark = pytest.mark.ffmpeg

if not _has_ffmpeg():
    pytestmark = pytest.mark.skip(reason="ffmpeg not found on PATH")


def _generate_wav(frequency=440, duration_s=3.0, sample_rate=44100) -> bytes:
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


def _get_hero_png(tmp_path: Path) -> Path:
    fixture = FIXTURE_DIR / "test_hero_1280x720.png"
    if fixture.exists():
        return fixture
    # Generate inline if fixture not present
    try:
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (1280, 720), (30, 100, 200))
        p = tmp_path / "hero.png"
        img.save(str(p), "PNG")
        return p
    except ImportError:
        pytest.skip("Pillow not installed and fixture not found")


@pytest.mark.ffmpeg
def test_image_plus_narration_produces_valid_mp4(tmp_path):
    hero = _get_hero_png(tmp_path)
    narr = tmp_path / "narration.wav"
    narr.write_bytes(_generate_wav(440, 3.0))
    output = tmp_path / "release.mp4"

    cmd = build_command(
        image_path=hero,
        narration_path=narr,
        output_path=output,
        duration_seconds=3.0,
        run_id="test-run",
    )

    proc = subprocess.run(cmd.args, capture_output=True, timeout=60)
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr.decode()[:500]}"
    assert output.exists()
    assert output.stat().st_size > 1000

    probe = run_ffprobe(output)
    report = validate_mp4(output, probe, max_file_bytes=500 * 1024 * 1024)

    assert report.valid, f"Validation failed: {report.violations}"
    assert report.width == 1280
    assert report.height == 720
    assert report.video_codec == "h264"
    assert report.audio_codec == "aac"


@pytest.mark.ffmpeg
def test_with_optional_score_produces_valid_mp4(tmp_path):
    hero = _get_hero_png(tmp_path)
    narr = tmp_path / "narration.wav"
    narr.write_bytes(_generate_wav(440, 3.0))
    score = tmp_path / "score.wav"
    score.write_bytes(_generate_wav(220, 3.0))
    output = tmp_path / "release_with_score.mp4"

    cmd = build_command(
        image_path=hero,
        narration_path=narr,
        output_path=output,
        duration_seconds=3.0,
        score_path=score,
        run_id="test-run-score",
    )

    proc = subprocess.run(cmd.args, capture_output=True, timeout=60)
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr.decode()[:500]}"

    probe = run_ffprobe(output)
    report = validate_mp4(output, probe, max_file_bytes=500 * 1024 * 1024)
    assert report.valid, f"Validation failed: {report.violations}"


@pytest.mark.ffmpeg
def test_full_decode_succeeds(tmp_path):
    hero = _get_hero_png(tmp_path)
    narr = tmp_path / "narration.wav"
    narr.write_bytes(_generate_wav(440, 3.0))
    output = tmp_path / "release_decode.mp4"

    cmd = build_command(
        image_path=hero,
        narration_path=narr,
        output_path=output,
        duration_seconds=3.0,
    )

    subprocess.run(cmd.args, capture_output=True, timeout=60, check=True)
    assert full_decode_check(output), "Full decode should succeed"


@pytest.mark.ffmpeg
def test_workspace_cleaned_after_assembly(tmp_path):
    hero = _get_hero_png(tmp_path)
    narr_data = _generate_wav(440, 3.0)
    narr_sha = hashlib.sha256(narr_data).hexdigest()

    ws = AssemblyWorkspace(
        tmp_root=tmp_path / "workspaces",
        run_id="test-run-clean",
        assembly_attempt_id="attempt-001",
    )

    with ws:
        ws.write_artifact("narration.wav", narr_data, narr_sha)
        assert not ws.is_empty()

    assert ws.is_empty() or not ws.directory.exists()

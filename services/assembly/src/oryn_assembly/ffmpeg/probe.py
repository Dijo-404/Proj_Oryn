"""
FFprobe wrapper for media validation (P2-12).

Runs ffprobe with JSON output mode. Never constructs shell strings.
Returns safe parsed output — no raw provider or ffprobe error strings in events.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ProbeResult:
    """Parsed ffprobe output. Contains only safe, normalized fields."""

    format_name: str
    duration_seconds: float
    size_bytes: int
    bit_rate: int
    video_streams: list[dict]
    audio_streams: list[dict]
    raw_format: dict  # Full format dict for diagnostics (not emitted in events)


def run_ffprobe(path: Path, ffprobe_bin: str = "ffprobe") -> ProbeResult:
    """
    Run ffprobe and return a parsed ProbeResult.

    Raises subprocess.CalledProcessError if ffprobe fails.
    Raises ValueError if output cannot be parsed.
    Never constructs a shell string.
    """
    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        str(path),
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        check=True,
        timeout=30,
    )

    try:
        data = json.loads(result.stdout.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("ffprobe returned non-JSON output") from exc

    fmt = data.get("format", {})
    streams = data.get("streams", [])

    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    duration_str = fmt.get("duration", "0")
    size_str = fmt.get("size", "0")
    bitrate_str = fmt.get("bit_rate", "0")

    return ProbeResult(
        format_name=fmt.get("format_name", ""),
        duration_seconds=float(duration_str),
        size_bytes=int(size_str),
        bit_rate=int(bitrate_str),
        video_streams=video_streams,
        audio_streams=audio_streams,
        raw_format=fmt,
    )


def get_ffprobe_version(ffprobe_bin: str = "ffprobe") -> str:
    """Return the ffprobe version string."""
    try:
        result = subprocess.run(
            [ffprobe_bin, "-version"],
            capture_output=True,
            timeout=10,
        )
        first_line = result.stdout.decode("utf-8").split("\n")[0]
        return first_line.strip()
    except Exception:
        return "unknown"


def full_decode_check(path: Path, ffmpeg_bin: str = "ffmpeg") -> bool:
    """
    Attempt a full decode of the file using ffmpeg's null muxer.

    Returns True if decode succeeds (exit code 0), False otherwise.
    """
    cmd = [
        ffmpeg_bin,
        "-v",
        "error",
        "-i",
        str(path),
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=60)
    return result.returncode == 0

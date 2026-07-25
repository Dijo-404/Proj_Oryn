"""
Media validation (P2-12).

All required validations for the web-720p-v1 output profile:
  - Container is MP4
  - One video stream
  - At least one audio stream
  - Width = 1280, Height = 720
  - Video codec resolves to H.264
  - Audio codec resolves to AAC
  - Pixel format = yuv420p
  - 0 < duration <= 60,000ms + 250ms tolerance
  - File size within configured maximum
  - Full decode exits successfully

Violations are stored as a safe list — no raw ffprobe output in events.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from oryn_assembly.ffmpeg.probe import ProbeResult, full_decode_check

REQUIRED_WIDTH = 1280
REQUIRED_HEIGHT = 720
MAX_DURATION_MS = 60_000
DURATION_TOLERANCE_MS = 250
MP4_FORMAT_NAMES = {"mov,mp4,m4a,3gp,3g2,mj2", "mp4"}
H264_CODEC_NAMES = {"h264", "libx264"}
AAC_CODEC_NAMES = {"aac"}
REQUIRED_PIXEL_FORMAT = "yuv420p"


@dataclass
class ValidationReport:
    """Safe validation report. Never contains raw provider output."""

    valid: bool = True
    duration_ms: float = 0.0
    width: int = 0
    height: int = 0
    video_codec: str = ""
    audio_codec: str = ""
    pixel_format: str = ""
    file_size_bytes: int = 0
    violations: list[str] = field(default_factory=list)

    def add_violation(self, msg: str) -> None:
        self.violations.append(msg)
        self.valid = False


def validate_mp4(
    path: Path,
    probe: ProbeResult,
    ffmpeg_bin: str = "ffmpeg",
    max_file_bytes: int = 500 * 1024 * 1024,
) -> ValidationReport:
    """
    Validate all required constraints for the web-720p-v1 profile.

    Returns a ValidationReport. Does not emit completion for invalid output.
    """
    report = ValidationReport()

    # Container
    fmt_names = {n.strip() for n in probe.format_name.split(",")}
    if not (fmt_names & MP4_FORMAT_NAMES or "mp4" in probe.format_name):
        report.add_violation(f"Container format '{probe.format_name}' is not MP4")

    # Streams
    if len(probe.video_streams) != 1:
        report.add_violation(
            f"Expected exactly 1 video stream, found {len(probe.video_streams)}"
        )
    if len(probe.audio_streams) < 1:
        report.add_violation("No audio streams found")

    # Video stream properties
    if probe.video_streams:
        vs = probe.video_streams[0]
        codec = vs.get("codec_name", "")
        pix_fmt = vs.get("pix_fmt", "")
        width = vs.get("width", 0)
        height = vs.get("height", 0)

        report.video_codec = codec
        report.width = width
        report.height = height
        report.pixel_format = pix_fmt

        if codec.lower() not in H264_CODEC_NAMES:
            report.add_violation(f"Video codec '{codec}' is not H.264")
        if pix_fmt != REQUIRED_PIXEL_FORMAT:
            report.add_violation(f"Pixel format '{pix_fmt}' is not {REQUIRED_PIXEL_FORMAT}")
        if width != REQUIRED_WIDTH or height != REQUIRED_HEIGHT:
            report.add_violation(
                f"Dimensions {width}x{height} do not match required {REQUIRED_WIDTH}x{REQUIRED_HEIGHT}"
            )

    # Audio stream properties
    if probe.audio_streams:
        aus = probe.audio_streams[0]
        audio_codec = aus.get("codec_name", "")
        report.audio_codec = audio_codec
        if audio_codec.lower() not in AAC_CODEC_NAMES:
            report.add_violation(f"Audio codec '{audio_codec}' is not AAC")

    # Duration
    duration_ms = probe.duration_seconds * 1000
    report.duration_ms = duration_ms
    if duration_ms <= 0:
        report.add_violation("Duration is zero or negative")
    elif duration_ms > MAX_DURATION_MS + DURATION_TOLERANCE_MS:
        report.add_violation(
            f"Duration {duration_ms:.0f}ms exceeds maximum "
            f"{MAX_DURATION_MS + DURATION_TOLERANCE_MS}ms"
        )

    # File size
    file_size = path.stat().st_size
    report.file_size_bytes = file_size
    if file_size > max_file_bytes:
        report.add_violation(
            f"File size {file_size} bytes exceeds maximum {max_file_bytes}"
        )

    # Full decode check (only if no violations so far to avoid wasting time)
    if report.valid:
        decode_ok = full_decode_check(path, ffmpeg_bin=ffmpeg_bin)
        if not decode_ok:
            report.add_violation("Full decode check failed")

    return report

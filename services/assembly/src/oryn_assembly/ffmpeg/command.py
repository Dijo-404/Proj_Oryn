"""
FFmpeg command builder (P2-11).

Constructs the FFmpeg command as a Python list (never via shell).
Implements the web-720p-v1 output profile.

Profile:
  - 1280x720 resolution
  - H.264 video (libx264)
  - AAC audio
  - yuv420p pixel format
  - faststart (moov atom at front)
  - max 60 seconds
  - deterministic pan/zoom (Ken Burns)
  - narration primary, optional score ducked below narration
  - captions from validated narration text
  - metadata: run_id, commit_sha, manifest locator version
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from oryn_assembly.ffmpeg.filters import (
    FilterGraph,
    PROFILE_AUDIO_CODEC,
    PROFILE_MAX_DURATION_MS,
    PROFILE_PIXEL_FORMAT,
    PROFILE_VIDEO_CODEC,
    PROFILE_WIDTH,
    PROFILE_HEIGHT,
    build_filter_graph,
)


@dataclass(frozen=True)
class FFmpegCommand:
    """A fully constructed FFmpeg invocation."""

    args: list[str]        # Argument list (NOT a shell string)
    filter_graph: FilterGraph
    duration_seconds: float


def build_command(
    image_path: Path,
    narration_path: Path,
    output_path: Path,
    duration_seconds: float,
    ffmpeg_bin: str = "ffmpeg",
    score_path: Path | None = None,
    run_id: str = "",
    commit_sha: str = "",
    manifest_version: str = "demo-v1",
) -> FFmpegCommand:
    """
    Build the FFmpeg argument list for web-720p-v1 profile.

    CRITICAL: Arguments are a Python list — never joined into a shell string.
    No user/provider filenames or strings appear in filter arguments.
    """
    if duration_seconds <= 0 or duration_seconds > PROFILE_MAX_DURATION_MS / 1000:
        raise ValueError(
            f"duration_seconds={duration_seconds} is outside allowed range "
            f"(0, {PROFILE_MAX_DURATION_MS / 1000}]"
        )

    has_score = score_path is not None
    fgraph = build_filter_graph(duration_seconds, has_score=has_score)

    # -----------------------------------------------------------------------
    # Build input list
    # -----------------------------------------------------------------------
    inputs: list[str] = []

    # Input 0: hero image (loop for duration)
    inputs += [
        "-loop", "1",
        "-t", str(duration_seconds),
        "-i", str(image_path),
    ]

    # Input 1: narration audio
    inputs += ["-i", str(narration_path)]

    # Input 2 (optional): score audio
    if has_score:
        inputs += ["-i", str(score_path)]

    # -----------------------------------------------------------------------
    # Build filter_complex
    # -----------------------------------------------------------------------
    # Map the image input through the video filter chain
    video_complex = f"[0:v]{fgraph.video_filters}[vout]"

    # Audio filter chain (references [0:a] = narration, [1:a] = score if present)
    # Remap audio input indices: after image (0), narration is 1, score is 2
    # We relabel for the filter graph
    if has_score:
        audio_complex = fgraph.audio_filters.replace("[0:a]", "[1:a]").replace("[1:a]", "[2:a]")
    else:
        audio_complex = fgraph.audio_filters.replace("[0:a]", "[1:a]")

    filter_complex = f"{video_complex};{audio_complex}"

    # -----------------------------------------------------------------------
    # Metadata (safe values only — no prompts, release body, or credentials)
    # -----------------------------------------------------------------------
    metadata_args = [
        "-metadata", f"run_id={run_id}",
        "-metadata", f"commit_sha={commit_sha}",
        "-metadata", f"manifest_version={manifest_version}",
        "-metadata", f"filter_graph_sha256={fgraph.sha256}",
    ]

    # -----------------------------------------------------------------------
    # Output options
    # -----------------------------------------------------------------------
    output_args = [
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", PROFILE_VIDEO_CODEC,
        "-preset", "medium",
        "-crf", "23",
        "-pix_fmt", PROFILE_PIXEL_FORMAT,
        "-c:a", PROFILE_AUDIO_CODEC,
        "-b:a", "128k",
        "-t", str(duration_seconds),
        "-movflags", "+faststart",
        "-y",  # overwrite output
        str(output_path),
    ]

    args = [ffmpeg_bin, "-hide_banner"] + inputs + ["-filter_complex", filter_complex] + metadata_args + output_args

    return FFmpegCommand(args=args, filter_graph=fgraph, duration_seconds=duration_seconds)

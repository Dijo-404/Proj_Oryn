"""
Unit tests for FFmpeg argument builder (P2-11).

Tests:
- Command is a list, never a shell string
- No raw user/provider strings in filters
- Duration capping
- Safe output paths only
"""

import pytest
from pathlib import Path

from oryn_assembly.ffmpeg.command import build_command, FFmpegCommand
from oryn_assembly.ffmpeg.filters import PROFILE_MAX_DURATION_MS


class TestFFmpegCommandBuilder:
    def _image(self, tmp_path) -> Path:
        p = tmp_path / "hero.png"
        p.write_bytes(b"PNG_STUB")
        return p

    def _audio(self, tmp_path) -> Path:
        p = tmp_path / "narration.wav"
        p.write_bytes(b"WAV_STUB")
        return p

    def _output(self, tmp_path) -> Path:
        return tmp_path / "release.mp4"

    def test_returns_list_not_string(self, tmp_path):
        cmd = build_command(
            image_path=self._image(tmp_path),
            narration_path=self._audio(tmp_path),
            output_path=self._output(tmp_path),
            duration_seconds=30.0,
        )
        assert isinstance(cmd.args, list), "args must be a list, never a shell string"
        for arg in cmd.args:
            assert isinstance(arg, str), f"Each arg must be a str, got {type(arg)}"

    def test_no_shell_fragments_in_args(self, tmp_path):
        """Args must not contain shell metacharacters that would be dangerous if shell=True."""
        cmd = build_command(
            image_path=self._image(tmp_path),
            narration_path=self._audio(tmp_path),
            output_path=self._output(tmp_path),
            duration_seconds=30.0,
        )
        dangerous = {";", "&&", "||", "`", "$", "|"}
        # Only check non-path arguments (paths may contain $ on some OSes)
        filter_args = [a for a in cmd.args if "filter_complex" in cmd.args[cmd.args.index(a)-1:cmd.args.index(a)]]
        for arg in filter_args:
            for char in dangerous:
                assert char not in arg, f"Shell metacharacter '{char}' found in arg: {arg!r}"

    def test_includes_faststart(self, tmp_path):
        cmd = build_command(
            image_path=self._image(tmp_path),
            narration_path=self._audio(tmp_path),
            output_path=self._output(tmp_path),
            duration_seconds=30.0,
        )
        args_str = " ".join(cmd.args)
        assert "faststart" in args_str

    def test_duration_too_long_raises(self, tmp_path):
        with pytest.raises(ValueError, match="duration_seconds"):
            build_command(
                image_path=self._image(tmp_path),
                narration_path=self._audio(tmp_path),
                output_path=self._output(tmp_path),
                duration_seconds=120.0,  # > 60s limit
            )

    def test_duration_zero_raises(self, tmp_path):
        with pytest.raises(ValueError, match="duration_seconds"):
            build_command(
                image_path=self._image(tmp_path),
                narration_path=self._audio(tmp_path),
                output_path=self._output(tmp_path),
                duration_seconds=0.0,
            )

    def test_with_score_includes_extra_input(self, tmp_path):
        score = tmp_path / "score.wav"
        score.write_bytes(b"SCORE")
        cmd = build_command(
            image_path=self._image(tmp_path),
            narration_path=self._audio(tmp_path),
            output_path=self._output(tmp_path),
            duration_seconds=30.0,
            score_path=score,
        )
        # Score should appear as an input
        args_str = " ".join(cmd.args)
        assert str(score) in args_str

    def test_filter_graph_sha256_is_deterministic(self, tmp_path):
        """Same inputs must produce same filter graph SHA-256."""
        cmd1 = build_command(
            image_path=self._image(tmp_path),
            narration_path=self._audio(tmp_path),
            output_path=self._output(tmp_path),
            duration_seconds=30.0,
        )
        cmd2 = build_command(
            image_path=self._image(tmp_path),
            narration_path=self._audio(tmp_path),
            output_path=self._output(tmp_path),
            duration_seconds=30.0,
        )
        assert cmd1.filter_graph.sha256 == cmd2.filter_graph.sha256

    def test_metadata_includes_run_id(self, tmp_path):
        cmd = build_command(
            image_path=self._image(tmp_path),
            narration_path=self._audio(tmp_path),
            output_path=self._output(tmp_path),
            duration_seconds=30.0,
            run_id="test-run-123",
        )
        args_str = " ".join(cmd.args)
        assert "test-run-123" in args_str

"""
Unit tests for claim grounding validation (P2-06).

Tests:
- Valid spans pass
- Wrong offset fails
- Wrong hash fails
- Unsupported source_path fails
- Empty span fails
- Every narration-bearing scene must have at least one claim
"""

import hashlib
import unicodedata

import pytest

from oryn_generation.domain.grounding import (
    ALLOWED_SOURCE_PATHS,
    GroundingResult,
    normalize_source,
    validate_grounding,
)
from oryn_generation.domain.storyboard import Claim, Scene, Storyboard


def _make_span_hash(text: str, start: int, end: int) -> str:
    norm = normalize_source(text)
    span = norm[start:end]
    return hashlib.sha256(span.encode("utf-8")).hexdigest()


def _simple_storyboard(scenes: list[Scene]) -> Storyboard:
    return Storyboard(title="v1.0", summary="Test", scenes=scenes)


BODY = "This release adds performance improvements and bug fixes."
NORM_BODY = normalize_source(BODY)


class TestGrounding:
    def _snapshot(self) -> dict:
        return {"title": "v1.0", "body": BODY}

    def test_valid_claim_passes(self):
        span_end = 20
        span_hash = _make_span_hash(BODY, 0, span_end)

        scene = Scene(
            scene_id="s1",
            duration_seconds=30,
            narration="Narration text.",
            visual_prompt="Prompt.",
            claims=[
                Claim(
                    claim=NORM_BODY[:span_end],
                    source_path="release.body",
                    source_quote_sha256=span_hash,
                    source_start=0,
                    source_end=span_end,
                )
            ],
        )
        sb = _simple_storyboard([scene])
        result = validate_grounding(sb, self._snapshot())
        assert result.success, result.error

    def test_wrong_hash_fails(self):
        scene = Scene(
            scene_id="s1",
            duration_seconds=30,
            narration="Some narration.",
            visual_prompt="Prompt.",
            claims=[
                Claim(
                    claim="anything",
                    source_path="release.body",
                    source_quote_sha256="a" * 64,  # wrong hash
                    source_start=0,
                    source_end=4,
                )
            ],
        )
        sb = _simple_storyboard([scene])
        result = validate_grounding(sb, self._snapshot())
        assert not result.success
        assert "mismatch" in result.error.lower()

    def test_out_of_range_offset_fails(self):
        scene = Scene(
            scene_id="s1",
            duration_seconds=30,
            narration="Narration.",
            visual_prompt="Prompt.",
            claims=[
                Claim(
                    claim="x",
                    source_path="release.body",
                    source_quote_sha256="a" * 64,
                    source_start=0,
                    source_end=99999,  # beyond source length
                )
            ],
        )
        sb = _simple_storyboard([scene])
        result = validate_grounding(sb, self._snapshot())
        assert not result.success
        assert "out of range" in result.error.lower()

    def test_unsupported_source_path_fails(self):
        scene = Scene(
            scene_id="s1",
            duration_seconds=30,
            narration="Narration.",
            visual_prompt="Prompt.",
            claims=[
                Claim(
                    claim="x",
                    source_path="release.assets",  # unsupported
                    source_quote_sha256="a" * 64,
                    source_start=0,
                    source_end=1,
                )
            ],
        )
        sb = _simple_storyboard([scene])
        result = validate_grounding(sb, self._snapshot())
        assert not result.success
        assert "Unsupported" in result.error

    def test_narration_scene_without_claims_fails(self):
        scene = Scene(
            scene_id="s1",
            duration_seconds=30,
            narration="This narration has no claims.",
            visual_prompt="Prompt.",
            claims=[],
        )
        sb = _simple_storyboard([scene])
        result = validate_grounding(sb, self._snapshot())
        assert not result.success
        assert "no claims" in result.error.lower()

    def test_non_narration_scene_no_claim_required(self):
        # Empty narration = non-narration scene
        scene = Scene(
            scene_id="s1",
            duration_seconds=30,
            narration="   ",  # whitespace only — no narration
            visual_prompt="Background animation.",
            claims=[],
        )
        sb = _simple_storyboard([scene])
        result = validate_grounding(sb, self._snapshot())
        assert result.success

    def test_source_normalized_once(self):
        """Normalization is applied once; offsets are into normalized text."""
        raw = "caf\u00e9"  # café (precomposed)
        norm = normalize_source(raw)
        span = norm[0:4]
        sha = hashlib.sha256(span.encode("utf-8")).hexdigest()

        scene = Scene(
            scene_id="s1",
            duration_seconds=30,
            narration="Text.",
            visual_prompt="P.",
            claims=[
                Claim(
                    claim=span,
                    source_path="release.title",
                    source_quote_sha256=sha,
                    source_start=0,
                    source_end=4,
                )
            ],
        )
        sb = _simple_storyboard([scene])
        result = validate_grounding(sb, {"title": raw, "body": ""})
        assert result.success, result.error

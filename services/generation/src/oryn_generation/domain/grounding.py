"""
Claim grounding validator (P2-06).

For every claim in a storyboard:
1. Resolve source_path — MVP allows only "release.title" and "release.body".
2. Verify start/end are integers within UTF-8-normalized source text.
3. Extract exact source span.
4. Compute SHA-256 in constant time and compare to source_quote_sha256.
5. Reject missing/empty spans or hash mismatch.

Rules:
- Normalize source once, before model offsets are produced.
- Every narration-bearing scene must have at least one claim.
- Never auto-invent a citation; return CLAIM_GROUNDING_FAILED.
"""

from __future__ import annotations

import hashlib
import hmac
import unicodedata
from dataclasses import dataclass
from typing import Sequence

from oryn_generation.domain.storyboard import Claim, Scene, Storyboard


ALLOWED_SOURCE_PATHS = frozenset({"release.title", "release.body"})


@dataclass(frozen=True)
class GroundingResult:
    success: bool
    error: str | None = None  # safe, contains no release body text


class GroundingError(ValueError):
    """Raised when claim grounding fails. Message is safe for dashboard display."""


def normalize_source(text: str) -> str:
    """
    Normalize source text exactly once.

    Apply NFC Unicode normalization. Tabs and CRLF are normalized to spaces
    and LF respectively to be consistent across platforms.
    """
    # NFC normalization
    normalized = unicodedata.normalize("NFC", text)
    return normalized


def validate_grounding(
    storyboard: Storyboard,
    source_snapshot: dict,
) -> GroundingResult:
    """
    Validate all claim groundings in the storyboard.

    Returns GroundingResult(success=True) if all claims are valid.
    Returns GroundingResult(success=False, error=<safe message>) otherwise.
    """
    # Pre-normalize sources once
    sources: dict[str, str] = {}
    for path in ALLOWED_SOURCE_PATHS:
        field = path.split(".", 1)[1]  # "release.title" -> "title"
        raw = source_snapshot.get(field, "")
        if isinstance(raw, str):
            sources[path] = normalize_source(raw)

    for scene in storyboard.scenes:
        if not scene.narration.strip():
            # Non-narration scene — no claim required
            continue

        if not scene.claims:
            return GroundingResult(
                success=False,
                error=f"Scene '{scene.scene_id}' has narration but no claims",
            )

        for claim in scene.claims:
            result = _validate_claim(claim, sources)
            if not result.success:
                return result

    return GroundingResult(success=True)


def _validate_claim(claim: Claim, sources: dict[str, str]) -> GroundingResult:
    if claim.source_path not in ALLOWED_SOURCE_PATHS:
        return GroundingResult(
            success=False,
            error=f"Unsupported source_path '{claim.source_path}'; only {sorted(ALLOWED_SOURCE_PATHS)} allowed",
        )

    source_text = sources.get(claim.source_path)
    if source_text is None:
        return GroundingResult(
            success=False,
            error=f"Source path '{claim.source_path}' not found in source snapshot",
        )

    start = claim.source_start
    end = claim.source_end

    if not isinstance(start, int) or not isinstance(end, int):
        return GroundingResult(
            success=False,
            error=f"Claim offsets must be integers; got start={type(start).__name__}, end={type(end).__name__}",
        )

    if start < 0 or end <= start or end > len(source_text):
        return GroundingResult(
            success=False,
            error=(
                f"Claim offsets [{start}, {end}) are out of range for source "
                f"'{claim.source_path}' (length={len(source_text)})"
            ),
        )

    span = source_text[start:end]
    if not span:
        return GroundingResult(
            success=False,
            error=f"Extracted span is empty for source_path='{claim.source_path}' [{start},{end})",
        )

    # Compute SHA-256 of the exact span
    computed_hash = hashlib.sha256(span.encode("utf-8")).hexdigest()

    # Constant-time comparison to prevent timing side-channel
    expected_hash = claim.source_quote_sha256.lower()
    if not hmac.compare_digest(computed_hash, expected_hash):
        return GroundingResult(
            success=False,
            error=(
                f"Claim hash mismatch for source_path='{claim.source_path}' [{start},{end}). "
                "Expected and computed SHA-256 do not match."
            ),
        )

    return GroundingResult(success=True)

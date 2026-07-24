"""
Storyboard domain model.

Reflects the shape from plan-2.md §P2-05 and shared-contracts.md.
All policy limits are enforced at construction time.
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Policy defaults (P2-05)
# ---------------------------------------------------------------------------

POLICY_MIN_SCENES = 1
POLICY_MAX_SCENES = 6
POLICY_MIN_DURATION_SECONDS = 30
POLICY_MAX_DURATION_SECONDS = 60
POLICY_MIN_SCENE_DURATION = 1
POLICY_MAX_SCENE_DURATION = 15
POLICY_MAX_NARRATION_CHARS = 1_500
POLICY_MAX_VISUAL_PROMPT_CHARS = 2_000


@dataclass(frozen=True)
class Claim:
    claim: str                   # Claim text
    source_path: str             # e.g. "release.title" or "release.body"
    source_quote_sha256: str     # 64-char lowercase hex of exact source span
    source_start: int            # UTF-8-normalized source start index (inclusive)
    source_end: int              # UTF-8-normalized source end index (exclusive)


@dataclass(frozen=True)
class Scene:
    scene_id: str
    duration_seconds: float
    narration: str
    visual_prompt: str
    claims: list[Claim] = field(default_factory=list)


@dataclass(frozen=True)
class Storyboard:
    title: str
    summary: str
    scenes: list[Scene]

    def __post_init__(self):
        _validate_storyboard(self)


def _validate_storyboard(sb: Storyboard) -> None:
    if not sb.title:
        raise ValueError("Storyboard title must not be empty")
    if not sb.scenes:
        raise ValueError("Storyboard must have at least one scene")

    n = len(sb.scenes)
    if n < POLICY_MIN_SCENES or n > POLICY_MAX_SCENES:
        raise ValueError(
            f"Storyboard scene count {n} violates policy [{POLICY_MIN_SCENES}, {POLICY_MAX_SCENES}]"
        )

    total_narration_chars = sum(len(s.narration) for s in sb.scenes)
    if total_narration_chars > POLICY_MAX_NARRATION_CHARS:
        raise ValueError(
            f"Total narration length {total_narration_chars} exceeds limit {POLICY_MAX_NARRATION_CHARS}"
        )

    total_duration = sum(s.duration_seconds for s in sb.scenes)
    if total_duration < POLICY_MIN_DURATION_SECONDS or total_duration > POLICY_MAX_DURATION_SECONDS:
        raise ValueError(
            f"Total duration {total_duration}s violates policy "
            f"[{POLICY_MIN_DURATION_SECONDS}, {POLICY_MAX_DURATION_SECONDS}]s"
        )

    for s in sb.scenes:
        if s.duration_seconds < POLICY_MIN_SCENE_DURATION or s.duration_seconds > POLICY_MAX_SCENE_DURATION:
            raise ValueError(
                f"Scene '{s.scene_id}' duration {s.duration_seconds}s violates policy "
                f"[{POLICY_MIN_SCENE_DURATION}, {POLICY_MAX_SCENE_DURATION}]s"
            )
        if len(s.visual_prompt) > POLICY_MAX_VISUAL_PROMPT_CHARS:
            raise ValueError(
                f"Scene '{s.scene_id}' visual_prompt length {len(s.visual_prompt)} "
                f"exceeds limit {POLICY_MAX_VISUAL_PROMPT_CHARS}"
            )


def storyboard_from_dict(data: dict) -> Storyboard:
    """Parse and validate a storyboard from a JSON-decoded dictionary."""
    try:
        scenes = []
        for raw_scene in data.get("scenes", []):
            claims = [
                Claim(
                    claim=c["claim"],
                    source_path=c["source_path"],
                    source_quote_sha256=c["source_quote_sha256"],
                    source_start=int(c["source_start"]),
                    source_end=int(c["source_end"]),
                )
                for c in raw_scene.get("claims", [])
            ]
            scenes.append(
                Scene(
                    scene_id=raw_scene["scene_id"],
                    duration_seconds=float(raw_scene["duration_seconds"]),
                    narration=raw_scene["narration"],
                    visual_prompt=raw_scene["visual_prompt"],
                    claims=claims,
                )
            )
        return Storyboard(
            title=data["title"],
            summary=data.get("summary", ""),
            scenes=scenes,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid storyboard JSON: {exc}") from exc

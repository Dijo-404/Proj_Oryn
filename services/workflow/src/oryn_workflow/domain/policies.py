"""Versioned orchestration policy independent from provider SDKs."""

from dataclasses import dataclass

from oryn_workflow.config import WorkflowSettings


@dataclass(frozen=True, slots=True)
class WorkflowPolicy:
    version: str
    maximum_cost_microusd: int
    maximum_runtime_seconds: int
    estimated_costs: dict[str, int]
    score_enabled: bool
    video_enabled: bool
    source_commit: str

    @classmethod
    def from_settings(cls, settings: WorkflowSettings) -> "WorkflowPolicy":
        return cls(
            version=settings.policy_version,
            maximum_cost_microusd=settings.max_cost_microusd,
            maximum_runtime_seconds=settings.max_runtime_seconds,
            estimated_costs={
                "script": settings.script_estimated_cost_microusd,
                "image": settings.image_estimated_cost_microusd,
                "voice": settings.voice_estimated_cost_microusd,
                "score": settings.score_estimated_cost_microusd,
                "video": settings.max_cost_microusd,
            },
            score_enabled=settings.score_enabled,
            video_enabled=settings.video_enabled,
            source_commit=settings.source_commit,
        )

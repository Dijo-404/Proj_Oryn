"""
Provider attempt tracking and sequencing (P2-02).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class AttemptRecord:
    """Mutable attempt record built during provider chain execution."""

    sequence: int
    provider: str
    model: str
    status: str = "started"      # started | succeeded | failed | unknown
    latency_ms: int | None = None
    estimated_cost_microusd: int | None = None
    actual_cost_microusd: int | None = None
    error_class: str | None = None
    fallback_from: str | None = None
    external_job_id_hash: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None

    def mark_succeeded(self, latency_ms: int, actual_cost: int | None = None) -> None:
        self.status = "succeeded"
        self.latency_ms = latency_ms
        self.actual_cost_microusd = actual_cost
        self.finished_at = datetime.now(timezone.utc)

    def mark_failed(self, error_class: str, latency_ms: int | None = None) -> None:
        self.status = "failed"
        self.error_class = error_class
        self.latency_ms = latency_ms
        self.finished_at = datetime.now(timezone.utc)

    def to_contract_dict(self) -> dict:
        return {
            "sequence": self.sequence,
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "latency_ms": self.latency_ms,
            "estimated_cost_microusd": self.estimated_cost_microusd,
            "actual_cost_microusd": self.actual_cost_microusd,
            "error_class": self.error_class,
            "fallback_from": self.fallback_from,
            "external_job_id_hash": self.external_job_id_hash,
        }


def total_cost(attempts: list[AttemptRecord]) -> int:
    """Sum actual costs in integer microdollars."""
    return sum(a.actual_cost_microusd or 0 for a in attempts)

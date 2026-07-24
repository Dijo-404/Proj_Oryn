"""Provider adapter base protocol and ProviderResult."""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class ProviderResult:
    """
    Normalized result from a provider adapter.

    No Genblaze/provider SDK types cross this boundary.
    Artifact data is in-memory bytes; the worker uploads it.
    """

    provider: str
    model: str
    data: bytes                              # Raw artifact bytes
    media_type: str                          # e.g. "application/json", "image/png"
    estimated_cost_microusd: int = 0
    actual_cost_microusd: int = 0
    latency_ms: int = 0
    safe_parameters: dict[str, Any] = field(default_factory=dict)
    genblaze_manifest: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class ProviderAdapter(Protocol):
    """Protocol every provider adapter must implement."""

    @property
    def provider_name(self) -> str:
        """Stable provider identifier (e.g. 'fake', 'gmicloud')."""
        ...

    def generate(self, request: dict[str, Any], timeout: float) -> ProviderResult:
        """
        Execute a generation request.

        No Genblaze/provider SDK types may appear in the signature or result.
        """
        ...

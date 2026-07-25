"""
Genblaze provider adapter stub.

This adapter is intentionally incomplete. It must NOT be activated until:
1. The Genblaze package versions/imports/APIs have been tested (day-zero compat).
2. The exact SDK methods, result shapes, and manifest format are recorded in the handoff.

Per P2-03: Do not assume an SDK method named in the idea document exists.
Record tested Genblaze package versions/imports/APIs in the handoff.
"""

from __future__ import annotations

from typing import Any

from oryn_generation.providers.base import ProviderResult
from oryn_generation.domain.failures import ErrorClass, ProviderError


class GenblazeAdapter:
    """
    Stub Genblaze adapter.

    Raises NotImplementedError until day-zero compatibility is confirmed.
    When implementing:
    - Verify actual Genblaze package import paths.
    - Record SDK version, model IDs, result shapes, and manifest format in handoff.
    - No SDK types may cross the adapter boundary (wrap in ProviderResult).
    - Store prompts only in the private Genblaze evidence/manifest path.
    - Events contain hashes only, never raw provider responses.
    """

    def __init__(self, api_key: str, modality: str) -> None:
        self._api_key = api_key
        self._modality = modality

    @property
    def provider_name(self) -> str:
        return "gmicloud"

    def generate(self, request: dict[str, Any], timeout: float) -> ProviderResult:
        raise NotImplementedError(
            "Genblaze adapter is not implemented yet. "
            "Complete day-zero compatibility test and record package version, "
            "import paths, API methods, and manifest format in docs/handoffs/plan-2.md "
            "before implementing this adapter."
        )

"""
Provider registry — builds ordered chain from policy YAML.

P2-03: Load ordered chains from versioned YAML. Validate provider, model,
modality, timeout, retry count, and optionality. No SDK types cross the boundary.
"""

from __future__ import annotations

from oryn_generation.policy import ProviderEntry, ProviderPolicy
from oryn_generation.providers.base import ProviderAdapter
from oryn_generation.providers.fake import FakeAdapter


def build_chain(
    policy: ProviderPolicy, modality: str, settings
) -> list[tuple[ProviderEntry, ProviderAdapter]]:
    """
    Build an ordered list of (entry, adapter) pairs for a given modality.

    Returns adapters in policy chain order. The caller iterates this list
    and falls back to the next entry on failure.
    """
    entries = policy.chains.get(modality, [])
    if not entries:
        raise ValueError(f"No chain configured for modality '{modality}'")

    result = []
    for entry in entries:
        adapter = _build_adapter(entry, settings)
        result.append((entry, adapter))
    return result


def _build_adapter(entry: ProviderEntry, settings) -> ProviderAdapter:
    provider = entry.provider
    if provider == "fake":
        return FakeAdapter()
    elif provider in ("gmicloud", "elevenlabs", "lmnt", "stability", "runway", "luma"):
        # Genblaze and live adapters — stub until day-zero compat
        from oryn_generation.providers.genblaze import GenblazeAdapter

        return GenblazeAdapter(
            api_key=_get_api_key(provider, settings),
            modality=entry.modality,
        )
    else:
        raise ValueError(f"No adapter implementation for provider '{provider}'")


def _get_api_key(provider: str, settings) -> str:
    keys = {
        "gmicloud": settings.gmicloud_api_key,
        "elevenlabs": settings.elevenlabs_api_key,
        "lmnt": settings.lmnt_api_key,
        "stability": settings.stability_api_key,
        "runway": settings.runway_api_key,
        "luma": settings.luma_api_key,
    }
    return keys.get(provider, "")

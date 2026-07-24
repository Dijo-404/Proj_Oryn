"""
Provider policy loader and validator.

Policy YAML format:
  version: "demo-v1"
  chains:
    script:
      - provider: fake
        model: fake-script-v1
        modality: script
        timeout_seconds: 30
        max_retries: 1
        optional: false
    image:
      - provider: fake
        model: fake-image-v1
        modality: image
        timeout_seconds: 60
        max_retries: 1
        optional: false
    ...
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml


VALID_MODALITIES = frozenset({"script", "image", "voice", "score", "video"})
VALID_PROVIDERS = frozenset({"fake", "gmicloud", "elevenlabs", "lmnt", "stability", "runway", "luma"})


@dataclass(frozen=True)
class ProviderEntry:
    provider: str
    model: str
    modality: str
    timeout_seconds: int
    max_retries: int
    optional: bool


@dataclass(frozen=True)
class ProviderPolicy:
    version: str
    chains: dict[str, list[ProviderEntry]]


def load_policy(path: Path) -> ProviderPolicy:
    """
    Load and validate a provider policy YAML file.

    Raises ValueError for:
    - Unknown/unsupported keys
    - Missing required fields
    - Unknown provider or modality
    - Duplicate entries in a chain (same provider+model)
    - Empty required chain (optional-only chain that has no non-optional entry)
    """
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    if not isinstance(raw, dict):
        raise ValueError("Policy YAML root must be a mapping")

    allowed_root_keys = {"version", "chains"}
    unknown = set(raw.keys()) - allowed_root_keys
    if unknown:
        raise ValueError(f"Unknown root keys in policy: {unknown}")

    version = raw.get("version")
    if not version or not isinstance(version, str):
        raise ValueError("Policy must have a non-empty string 'version'")

    raw_chains = raw.get("chains", {})
    if not isinstance(raw_chains, dict):
        raise ValueError("'chains' must be a mapping")

    chains: dict[str, list[ProviderEntry]] = {}
    for modality, entries in raw_chains.items():
        if modality not in VALID_MODALITIES:
            raise ValueError(f"Unknown modality '{modality}' in chains")
        if not isinstance(entries, list) or len(entries) == 0:
            raise ValueError(f"Chain for modality '{modality}' must be a non-empty list")

        seen = set()
        parsed: list[ProviderEntry] = []
        for i, entry in enumerate(entries):
            _validate_entry_keys(modality, i, entry)
            provider = str(entry["provider"])
            model = str(entry["model"])
            if provider not in VALID_PROVIDERS:
                raise ValueError(
                    f"Unknown provider '{provider}' in chain '{modality}[{i}]'"
                )
            key = (provider, model)
            if key in seen:
                raise ValueError(
                    f"Duplicate chain entry (provider={provider}, model={model}) in '{modality}'"
                )
            seen.add(key)

            timeout = int(entry.get("timeout_seconds", 30))
            max_retries = int(entry.get("max_retries", 1))
            optional = bool(entry.get("optional", False))

            if timeout <= 0:
                raise ValueError(f"timeout_seconds must be > 0 in '{modality}[{i}]'")
            if max_retries < 0:
                raise ValueError(f"max_retries must be >= 0 in '{modality}[{i}]'")

            parsed.append(
                ProviderEntry(
                    provider=provider,
                    model=model,
                    modality=modality,
                    timeout_seconds=timeout,
                    max_retries=max_retries,
                    optional=optional,
                )
            )

        # Ensure at least one required (non-optional) entry
        if all(e.optional for e in parsed):
            raise ValueError(
                f"Chain '{modality}' must have at least one non-optional provider entry"
            )

        chains[modality] = parsed

    return ProviderPolicy(version=version, chains=chains)


_REQUIRED_ENTRY_KEYS = {"provider", "model"}
_ALLOWED_ENTRY_KEYS = {"provider", "model", "modality", "timeout_seconds", "max_retries", "optional"}


def _validate_entry_keys(modality: str, index: int, entry: dict) -> None:
    if not isinstance(entry, dict):
        raise ValueError(f"Entry '{modality}[{index}]' must be a mapping")
    unknown = set(entry.keys()) - _ALLOWED_ENTRY_KEYS
    if unknown:
        raise ValueError(f"Unknown keys {unknown} in '{modality}[{index}]'")
    missing = _REQUIRED_ENTRY_KEYS - set(entry.keys())
    if missing:
        raise ValueError(f"Missing required keys {missing} in '{modality}[{index}]'")

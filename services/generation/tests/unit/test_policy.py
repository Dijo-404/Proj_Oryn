"""
Unit tests for provider policy YAML loading and validation.

Tests that:
- Valid YAML loads correctly
- Unknown keys are rejected
- Duplicate chain entries are rejected
- Invalid providers are rejected
- Chains without required entries are rejected
"""

import textwrap
from pathlib import Path

import pytest

from oryn_generation.policy import load_policy


def _write_yaml(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "policy.yaml"
    p.write_text(textwrap.dedent(content), encoding="utf-8")
    return p


class TestPolicyLoading:
    def test_loads_fake_policy(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "fake-v1"
            chains:
              script:
                - provider: fake
                  model: fake-script-v1
                  timeout_seconds: 10
                  max_retries: 0
                  optional: false
        """,
        )
        policy = load_policy(path)
        assert policy.version == "fake-v1"
        assert "script" in policy.chains
        assert policy.chains["script"][0].provider == "fake"

    def test_rejects_unknown_root_keys(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "v1"
            chains:
              script:
                - provider: fake
                  model: m
                  optional: false
            extra_key: oops
        """,
        )
        with pytest.raises(ValueError, match="Unknown root keys"):
            load_policy(path)

    def test_rejects_unknown_entry_keys(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "v1"
            chains:
              script:
                - provider: fake
                  model: m
                  optional: false
                  secret: value
        """,
        )
        with pytest.raises(ValueError, match="Unknown keys"):
            load_policy(path)

    def test_rejects_unknown_provider(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "v1"
            chains:
              script:
                - provider: openai
                  model: gpt-4
                  optional: false
        """,
        )
        with pytest.raises(ValueError, match="Unknown provider"):
            load_policy(path)

    def test_rejects_duplicate_chain_entries(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "v1"
            chains:
              script:
                - provider: fake
                  model: fake-v1
                  optional: false
                - provider: fake
                  model: fake-v1
                  optional: true
        """,
        )
        with pytest.raises(ValueError, match="Duplicate chain entry"):
            load_policy(path)

    def test_rejects_all_optional_chain(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "v1"
            chains:
              script:
                - provider: fake
                  model: fake-v1
                  optional: true
        """,
        )
        with pytest.raises(ValueError, match="at least one non-optional"):
            load_policy(path)

    def test_rejects_empty_chain(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "v1"
            chains:
              script: []
        """,
        )
        with pytest.raises(ValueError, match="non-empty list"):
            load_policy(path)

    def test_rejects_negative_timeout(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "v1"
            chains:
              script:
                - provider: fake
                  model: m
                  timeout_seconds: -1
                  optional: false
        """,
        )
        with pytest.raises(ValueError, match="timeout_seconds"):
            load_policy(path)

    def test_loads_multi_provider_fallback(self, tmp_path):
        path = _write_yaml(
            tmp_path,
            """
            version: "demo-v1"
            chains:
              script:
                - provider: gmicloud
                  model: model-a
                  timeout_seconds: 60
                  max_retries: 1
                  optional: false
                - provider: fake
                  model: fake-v1
                  timeout_seconds: 10
                  max_retries: 0
                  optional: true
        """,
        )
        policy = load_policy(path)
        assert len(policy.chains["script"]) == 2
        assert policy.chains["script"][0].provider == "gmicloud"
        assert policy.chains["script"][1].optional is True

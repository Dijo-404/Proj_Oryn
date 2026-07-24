import pytest
from oryn_contracts import RunState

from oryn_workflow.domain.costs import can_reserve, remaining_budget
from oryn_workflow.domain.states import retry_target, transition


def test_state_transitions_are_pure_and_frozen() -> None:
    assert transition("RECEIVED", RunState.SCRIPTING) == "SCRIPTING"
    with pytest.raises(ValueError):
        transition("RECEIVED", RunState.PUBLISHED)
    with pytest.raises(ValueError):
        transition("PUBLISHED", RunState.FAILED)


def test_retry_uses_stored_stage_only() -> None:
    assert retry_target("ASSEMBLING") is RunState.ASSEMBLING
    with pytest.raises(ValueError):
        retry_target("ARBITRARY")


def test_budget_math_is_integer_only() -> None:
    assert remaining_budget(500_000, 120_000, 90_000) == 380_000
    assert can_reserve(500_000, 120_000, 90_000, 380_000)
    assert not can_reserve(500_000, 120_000, 90_000, 380_001)
    with pytest.raises(ValueError):
        remaining_budget(1, -1, 0)

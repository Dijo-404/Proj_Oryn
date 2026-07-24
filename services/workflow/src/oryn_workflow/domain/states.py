"""Pure transition helpers over the frozen state enum."""

from oryn_contracts.states import RETRY_TARGETS, RunState, require_transition


def transition(current: str, target: RunState) -> str:
    current_state = RunState(current)
    require_transition(current_state, target)
    return target.value


def retry_target(failed_stage: str | None) -> RunState:
    if failed_stage is None:
        raise ValueError("failed run has no failed_stage")
    try:
        return RETRY_TARGETS[failed_stage]
    except KeyError as exc:
        raise ValueError(f"unsupported failed stage: {failed_stage}") from exc

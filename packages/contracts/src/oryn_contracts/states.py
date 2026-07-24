"""The Workflow-owned frozen run-state machine."""

from enum import StrEnum


class RunState(StrEnum):
    RECEIVED = "RECEIVED"
    SCRIPTING = "SCRIPTING"
    GENERATING = "GENERATING"
    ASSEMBLING = "ASSEMBLING"
    PROVENANCE_PREPARING = "PROVENANCE_PREPARING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    PROVENANCE_SIGNING = "PROVENANCE_SIGNING"
    PUBLISHING = "PUBLISHING"
    PUBLISHED = "PUBLISHED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_STATES = frozenset({RunState.PUBLISHED, RunState.REJECTED, RunState.CANCELLED})
PROCESSING_STATES = frozenset(
    {
        RunState.RECEIVED,
        RunState.SCRIPTING,
        RunState.GENERATING,
        RunState.ASSEMBLING,
        RunState.PROVENANCE_PREPARING,
        RunState.AWAITING_APPROVAL,
        RunState.PROVENANCE_SIGNING,
        RunState.PUBLISHING,
    }
)
CANCELLABLE_STATES = frozenset(
    {
        RunState.RECEIVED,
        RunState.SCRIPTING,
        RunState.GENERATING,
        RunState.ASSEMBLING,
        RunState.AWAITING_APPROVAL,
    }
)

FORWARD_TRANSITIONS = frozenset(
    {
        (RunState.RECEIVED, RunState.SCRIPTING),
        (RunState.SCRIPTING, RunState.GENERATING),
        (RunState.GENERATING, RunState.ASSEMBLING),
        (RunState.ASSEMBLING, RunState.PROVENANCE_PREPARING),
        (RunState.PROVENANCE_PREPARING, RunState.AWAITING_APPROVAL),
        (RunState.AWAITING_APPROVAL, RunState.REJECTED),
        (RunState.AWAITING_APPROVAL, RunState.PROVENANCE_SIGNING),
        (RunState.PROVENANCE_SIGNING, RunState.PUBLISHING),
        (RunState.PUBLISHING, RunState.PUBLISHED),
    }
)

RETRY_TARGETS = {
    "SCRIPTING": RunState.SCRIPTING,
    "GENERATION": RunState.GENERATING,
    "ASSEMBLING": RunState.ASSEMBLING,
    "PROVENANCE_PREPARING": RunState.PROVENANCE_PREPARING,
    "PROVENANCE_SIGNING": RunState.PROVENANCE_SIGNING,
    "PUBLISHING": RunState.PUBLISHING,
}


def can_transition(current: RunState, target: RunState) -> bool:
    if current in TERMINAL_STATES:
        return False
    if (current, target) in FORWARD_TRANSITIONS:
        return True
    if target is RunState.FAILED and current in PROCESSING_STATES:
        return True
    return target is RunState.CANCELLED and current in CANCELLABLE_STATES


def require_transition(current: RunState, target: RunState) -> None:
    if not can_transition(current, target):
        raise ValueError(f"illegal run transition: {current} -> {target}")

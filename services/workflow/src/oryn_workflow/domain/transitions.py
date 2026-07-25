"""Run mutation that always increments the optimistic concurrency version."""

from datetime import UTC, datetime

import structlog
from oryn_contracts import RunState

from oryn_workflow.persistence.models import Run

from .states import transition


def move_run(run: Run, target: RunState) -> None:
    previous = run.state
    run.state = transition(run.state, target)
    run.state_version += 1
    run.updated_at = datetime.now(UTC)
    structlog.get_logger().info(
        "run_state_transition",
        run_id=run.id,
        previous_state=previous,
        state=run.state,
        state_version=run.state_version,
    )


def retry_run(run: Run, target: RunState) -> None:
    if RunState(run.state) is not RunState.FAILED:
        raise ValueError("only a failed run can retry")
    previous = run.state
    run.state = target.value
    run.failed_stage = None
    run.state_version += 1
    run.updated_at = datetime.now(UTC)
    structlog.get_logger().info(
        "run_state_retry",
        run_id=run.id,
        previous_state=previous,
        state=run.state,
        state_version=run.state_version,
    )

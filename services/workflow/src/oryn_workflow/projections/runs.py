"""Frozen RunView projection with safe failure/provider fields only."""

from typing import Any

from oryn_contracts import RunState
from oryn_contracts.http import RunView
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from oryn_workflow.persistence.models import Approval, Run, RunFailure, RunStep


async def run_view(session: AsyncSession, run: Run) -> dict[str, Any]:
    steps = (
        await session.scalars(
            select(RunStep).where(RunStep.run_id == run.id).order_by(RunStep.started_at, RunStep.id)
        )
    ).all()
    approval = await session.scalar(select(Approval).where(Approval.run_id == run.id))
    failure = await session.scalar(
        select(RunFailure)
        .where(RunFailure.run_id == run.id)
        .order_by(RunFailure.occurred_at.desc())
        .limit(1)
    )
    completed = sum(step.state in {"COMPLETED", "SKIPPED"} for step in steps)
    view = {
        "id": run.id,
        "project_id": run.project_id,
        "repository_full_name": run.repository_full_name,
        "github_release_id": run.github_release_id,
        "tag_name": run.tag_name,
        "commit_sha": run.commit_sha,
        "state": run.state,
        "state_version": run.state_version,
        "policy_version": run.policy_version,
        "progress": {"completed_steps": completed, "total_steps": len(steps)},
        "steps": [
            {
                "id": step.id,
                "step_type": step.step_type,
                "state": step.state,
                "attempt_count": step.attempt_count,
                "provider": step.provider,
                "model": step.model,
                "actual_cost_microusd": step.actual_cost_microusd,
                "started_at": step.started_at,
                "finished_at": step.finished_at,
                "error_code": step.error_code,
            }
            for step in steps
        ],
        "artifacts": run.artifacts,
        "candidate_manifest": run.candidate_manifest,
        "candidate_payload_sha256": run.candidate_payload_sha256,
        "final_manifest": run.final_manifest,
        "approval": (
            {
                "id": approval.id,
                "decision": approval.decision,
                "reviewer_id": approval.reviewer_id,
                "reason": approval.reason,
                "candidate_payload_sha256": approval.candidate_payload_sha256,
                "decided_at": approval.decided_at,
            }
            if approval
            else None
        ),
        "failure": (
            {
                "stage": failure.stage,
                "code": failure.code,
                "retryable": failure.retryable,
                "safe_message": failure.safe_message,
                "occurred_at": failure.occurred_at,
            }
            if failure
            else None
        ),
        "estimated_cost_microusd": run.estimated_cost_microusd,
        "actual_cost_microusd": run.actual_cost_microusd,
        "publication": run.publication,
        "notification": run.notification,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
    }
    view["state"] = RunState(run.state)
    return RunView.model_validate(view).model_dump()

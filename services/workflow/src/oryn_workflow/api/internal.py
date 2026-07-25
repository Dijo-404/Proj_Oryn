"""Read projections and authenticated commands for the Edge BFF."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response, status
from oryn_platform.ids import new_ulid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oryn_workflow.domain.exceptions import WorkflowError
from oryn_workflow.persistence.models import OutboxEvent, Run, RunStep
from oryn_workflow.projections import run_view
from oryn_workflow.services import WorkflowEngine

from .models import (
    ApprovalRequest,
    RejectionRequest,
    RetryRequest,
    RunPage,
    RunView,
    StateVersionRequest,
    VerificationView,
)


def build_internal_router(
    session_factory: async_sessionmaker[AsyncSession],
    engine: WorkflowEngine,
) -> APIRouter:
    router = APIRouter(prefix="/internal/v1", tags=["internal"])

    async def get_run(session: AsyncSession, run_id: str, *, lock: bool = False) -> Run:
        run = await session.get(Run, run_id, with_for_update=lock)
        if run is None:
            raise WorkflowError("NOT_FOUND", "Run was not found.", 404)
        return run

    @router.get("/runs", response_model=RunPage)
    async def list_runs(
        project_id: str | None = None,
        state: str | None = None,
        tag: str | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> dict[str, object]:
        statement = select(Run)
        if project_id is not None:
            statement = statement.where(Run.project_id == project_id)
        if state is not None:
            statement = statement.where(Run.state == state)
        if tag is not None:
            statement = statement.where(Run.tag_name == tag)
        if created_from is not None:
            statement = statement.where(Run.created_at >= created_from)
        if created_to is not None:
            statement = statement.where(Run.created_at <= created_to)
        if cursor is not None:
            statement = statement.where(Run.id < cursor)
        statement = statement.order_by(Run.created_at.desc(), Run.id.desc()).limit(limit + 1)
        async with session_factory() as session:
            rows = list((await session.scalars(statement)).all())
            more = len(rows) > limit
            rows = rows[:limit]
            return {
                "items": [await run_view(session, item) for item in rows],
                "next_cursor": rows[-1].id if more else None,
            }

    @router.get("/runs/{run_id}", response_model=RunView)
    async def read_run(run_id: str) -> dict[str, object]:
        async with session_factory() as session:
            return await run_view(session, await get_run(session, run_id))

    @router.get("/runs/{run_id}/artifacts", response_model=list[dict[str, object]])
    async def artifacts(run_id: str) -> list[dict[str, object]]:
        async with session_factory() as session:
            run = await get_run(session, run_id)
            return run.artifacts

    @router.post(
        "/runs/{run_id}/approve",
        response_model=RunView,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def approve(
        run_id: str,
        body: ApprovalRequest,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
        reviewer_id: Annotated[str, Header(alias="X-Reviewer-Id", min_length=1)],
    ) -> dict[str, object]:
        return await engine.decide(
            run_id,
            decision="approved",
            reviewer_id=reviewer_id,
            state_version=body.state_version,
            candidate_payload_sha256=body.candidate_payload_sha256,
            idempotency_key=idempotency_key,
        )

    @router.post(
        "/runs/{run_id}/reject",
        response_model=RunView,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def reject(
        run_id: str,
        body: RejectionRequest,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
        reviewer_id: Annotated[str, Header(alias="X-Reviewer-Id", min_length=1)],
    ) -> dict[str, object]:
        return await engine.decide(
            run_id,
            decision="rejected",
            reviewer_id=reviewer_id,
            state_version=body.state_version,
            candidate_payload_sha256=body.candidate_payload_sha256,
            idempotency_key=idempotency_key,
            reason=body.reason,
        )

    @router.post(
        "/runs/{run_id}/retry",
        response_model=RunView,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def retry(
        run_id: str,
        body: RetryRequest,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
    ) -> dict[str, object]:
        return await engine.retry(
            run_id,
            state_version=body.state_version,
            idempotency_key=idempotency_key,
            failed_stage=body.failed_stage,
        )

    @router.post(
        "/runs/{run_id}/cancel",
        response_model=RunView,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def cancel(
        run_id: str,
        body: StateVersionRequest,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
    ) -> dict[str, object]:
        return await engine.cancel(
            run_id,
            state_version=body.state_version,
            idempotency_key=idempotency_key,
        )

    @router.post(
        "/runs/{run_id}/verify",
        response_model=VerificationView,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def verify(run_id: str, body: StateVersionRequest) -> dict[str, object]:
        async with session_factory() as session:
            run = await get_run(session, run_id)
            if run.state_version != body.state_version:
                raise WorkflowError(
                    "STATE_VERSION_CONFLICT",
                    "The run changed after verification was requested.",
                )
        return {"operation_id": new_ulid(), "run_id": run_id, "status": "REQUESTED"}

    @router.get("/public-keys/{key_id}")
    async def public_key(key_id: str) -> Response:
        raise WorkflowError(
            "NOT_CONFIGURED",
            f"Public key {key_id} is supplied by Provenance during integration.",
            501,
        )

    @router.get("/metrics")
    async def operational_metrics() -> dict[str, object]:
        async with session_factory() as session:
            states = (
                await session.execute(select(Run.state, func.count()).group_by(Run.state))
            ).all()
            providers = (
                await session.execute(
                    select(
                        RunStep.provider,
                        func.count(),
                        func.coalesce(func.sum(RunStep.actual_cost_microusd), 0),
                    )
                    .where(RunStep.provider.is_not(None))
                    .group_by(RunStep.provider)
                )
            ).all()
            pending_outbox = await session.scalar(
                select(func.count())
                .select_from(OutboxEvent)
                .where(OutboxEvent.state.in_(["PENDING", "FAILED"]))
            )
        return {
            "runs_by_state": {state: count for state, count in states},
            "provider_steps": {
                provider: {"count": count, "actual_cost_microusd": cost}
                for provider, count, cost in providers
            },
            "outbox_pending": pending_outbox or 0,
        }

    return router

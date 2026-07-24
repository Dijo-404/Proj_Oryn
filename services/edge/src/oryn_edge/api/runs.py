"""Frozen dashboard API backed by Workflow projections and commands."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from oryn_contracts import ArtifactRef
from oryn_contracts.http import (
    ApprovalRequest,
    RejectionRequest,
    RetryRequest,
    RunPage,
    RunView,
    StateVersionRequest,
    VerificationView,
)
from pydantic import BaseModel

from oryn_edge.api.dependencies import csrf_reviewer, current_reviewer
from oryn_edge.persistence import User
from oryn_edge.services.storage import ArtifactAccess
from oryn_edge.services.workflow import WorkflowClient

router = APIRouter(tags=["runs"])


class DownloadUrlView(BaseModel):
    url: str
    expires_in_seconds: int


@router.get("/v1/runs", response_model=RunPage)
async def list_runs(
    request: Request,
    _: Annotated[User, Depends(current_reviewer)],
    project_id: str | None = None,
    state: str | None = None,
    tag: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RunPage:
    workflow: WorkflowClient = request.app.state.workflow
    params = {
        key: value.isoformat() if isinstance(value, datetime) else value
        for key, value in {
            "project_id": project_id,
            "state": state,
            "tag": tag,
            "created_from": created_from,
            "created_to": created_to,
            "cursor": cursor,
            "limit": limit,
        }.items()
        if value is not None
    }
    return await workflow.list_runs(params)


@router.get("/v1/runs/{run_id}", response_model=RunView)
async def read_run(
    run_id: str,
    request: Request,
    _: Annotated[User, Depends(current_reviewer)],
) -> RunView:
    workflow: WorkflowClient = request.app.state.workflow
    return await workflow.get_run(run_id)


async def _run_action(
    request: Request,
    user: User,
    run_id: str,
    action: str,
    body: dict[str, Any],
    idempotency_key: str,
) -> RunView:
    workflow: WorkflowClient = request.app.state.workflow
    return await workflow.action(
        run_id,
        action,
        body,
        idempotency_key,
        user.id,
    )


@router.post(
    "/v1/runs/{run_id}/approve",
    response_model=RunView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def approve(
    run_id: str,
    body: ApprovalRequest,
    request: Request,
    user: Annotated[User, Depends(csrf_reviewer)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
) -> RunView:
    return await _run_action(
        request,
        user,
        run_id,
        "approve",
        body.model_dump(mode="json"),
        idempotency_key,
    )


@router.post(
    "/v1/runs/{run_id}/reject",
    response_model=RunView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reject(
    run_id: str,
    body: RejectionRequest,
    request: Request,
    user: Annotated[User, Depends(csrf_reviewer)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
) -> RunView:
    return await _run_action(
        request,
        user,
        run_id,
        "reject",
        body.model_dump(mode="json"),
        idempotency_key,
    )


@router.post(
    "/v1/runs/{run_id}/retry",
    response_model=RunView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry(
    run_id: str,
    body: RetryRequest,
    request: Request,
    user: Annotated[User, Depends(csrf_reviewer)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
) -> RunView:
    return await _run_action(
        request,
        user,
        run_id,
        "retry",
        body.model_dump(mode="json"),
        idempotency_key,
    )


@router.post(
    "/v1/runs/{run_id}/cancel",
    response_model=RunView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def cancel(
    run_id: str,
    body: StateVersionRequest,
    request: Request,
    user: Annotated[User, Depends(csrf_reviewer)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
) -> RunView:
    return await _run_action(
        request,
        user,
        run_id,
        "cancel",
        body.model_dump(mode="json"),
        idempotency_key,
    )


@router.get("/v1/runs/{run_id}/artifacts", response_model=list[ArtifactRef])
async def list_artifacts(
    run_id: str,
    request: Request,
    _: Annotated[User, Depends(current_reviewer)],
) -> list[dict[str, Any]]:
    workflow: WorkflowClient = request.app.state.workflow
    return await workflow.artifacts(run_id)


@router.post(
    "/v1/runs/{run_id}/verify",
    response_model=VerificationView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def verify(
    run_id: str,
    body: StateVersionRequest,
    request: Request,
    _: Annotated[User, Depends(csrf_reviewer)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
) -> VerificationView:
    del idempotency_key
    workflow: WorkflowClient = request.app.state.workflow
    return await workflow.verify(run_id, body)


@router.get("/v1/artifacts/{artifact_id}/download-url", response_model=DownloadUrlView)
async def download_url(
    artifact_id: str,
    request: Request,
    _: Annotated[User, Depends(current_reviewer)],
) -> dict[str, object]:
    access: ArtifactAccess = request.app.state.artifact_access
    return {
        "url": await access.download_url(artifact_id),
        "expires_in_seconds": 300,
    }


@router.get("/v1/public-keys/{key_id}", response_class=Response)
async def public_key(
    key_id: str,
    request: Request,
    _: Annotated[User, Depends(current_reviewer)],
) -> Response:
    workflow: WorkflowClient = request.app.state.workflow
    return Response(
        content=await workflow.public_key(key_id),
        media_type="application/x-pem-file",
    )

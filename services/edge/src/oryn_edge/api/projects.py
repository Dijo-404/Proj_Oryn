"""Allowlisted project registration and listing."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, status
from oryn_platform.ids import new_ulid
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oryn_edge.api.dependencies import csrf_reviewer, current_reviewer
from oryn_edge.persistence import GitHubInstallation, Project, User
from oryn_edge.services.errors import EdgeError


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    github_repository_id: int = Field(gt=0)
    repository_full_name: str = Field(pattern=r"^[^/\s]+/[^/\s]+$")
    github_installation_id: int = Field(gt=0)
    default_branch: str = Field(default="main", min_length=1, max_length=255)


class ProjectView(ProjectCreate):
    id: str
    active: bool
    created_at: datetime


class ProjectPage(BaseModel):
    items: list[ProjectView]
    next_cursor: str | None


router = APIRouter(prefix="/v1/projects", tags=["projects"])


@router.get("", response_model=ProjectPage)
async def list_projects(
    request: Request,
    _: Annotated[User, Depends(current_reviewer)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict[str, object]:
    sessions: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    statement = select(Project)
    if cursor is not None:
        statement = statement.where(Project.id > cursor)
    statement = statement.order_by(Project.id).limit(limit + 1)
    async with sessions() as session:
        rows = list((await session.scalars(statement)).all())
    more = len(rows) > limit
    rows = rows[:limit]
    return {
        "items": [
            {
                "id": row.id,
                "github_repository_id": row.github_repository_id,
                "repository_full_name": row.repository_full_name,
                "github_installation_id": row.github_installation_id,
                "default_branch": row.default_branch,
                "active": row.active,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "next_cursor": rows[-1].id if more else None,
    }


@router.post("", response_model=ProjectView, status_code=status.HTTP_201_CREATED)
async def create_project(
    request: Request,
    body: ProjectCreate,
    _: Annotated[User, Depends(csrf_reviewer)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
) -> Project:
    del idempotency_key
    sessions: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    project = Project(
        id=new_ulid(),
        github_repository_id=body.github_repository_id,
        repository_full_name=body.repository_full_name,
        github_installation_id=body.github_installation_id,
        default_branch=body.default_branch,
        active=True,
    )
    try:
        async with sessions() as session, session.begin():
            installation = await session.get(GitHubInstallation, body.github_installation_id)
            if installation is None:
                session.add(
                    GitHubInstallation(
                        installation_id=body.github_installation_id,
                        active=True,
                    )
                )
            session.add(project)
    except IntegrityError as exc:
        raise EdgeError(
            "PROJECT_CONFLICT",
            "The GitHub repository is already registered.",
            409,
        ) from exc
    return project

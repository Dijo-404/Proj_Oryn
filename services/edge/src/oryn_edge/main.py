"""Edge HTTP and outbox-relay process entrypoints."""

import argparse
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from oryn_platform.health import check_readiness
from oryn_platform.ids import new_ulid
from oryn_platform.messaging import AioPikaPublisher, RabbitConnection, RabbitConnectionSettings
from oryn_platform.observability import configure_logging
from oryn_platform.outbox import OutboxRelay
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from starlette.middleware.base import RequestResponseEndpoint

from oryn_edge.api.auth import OAuthClient
from oryn_edge.api.auth import router as auth_router
from oryn_edge.api.projects import router as projects_router
from oryn_edge.api.runs import router as runs_router
from oryn_edge.api.webhooks_github import router as github_webhook_router
from oryn_edge.auth.sessions import SessionManager
from oryn_edge.auth.state import OAuthStateCodec
from oryn_edge.config import EdgeSettings
from oryn_edge.github.client import GitHubAppClient, GitHubOAuthClient
from oryn_edge.github.tags import GitDataClient
from oryn_edge.persistence import OutboxEvent, create_session_factory
from oryn_edge.services.errors import EdgeError
from oryn_edge.services.storage import (
    ArtifactAccess,
    DevelopmentArtifactAccess,
    FilesystemSnapshotStore,
    SnapshotStore,
)
from oryn_edge.services.webhooks import GitHubWebhookService
from oryn_edge.services.workflow import HttpWorkflowClient, WorkflowClient


def create_app(
    *,
    settings: EdgeSettings | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    engine_override: AsyncEngine | None = None,
    github: GitDataClient | None = None,
    oauth: OAuthClient | None = None,
    snapshots: SnapshotStore | None = None,
    workflow: WorkflowClient | None = None,
    artifact_access: ArtifactAccess | None = None,
) -> FastAPI:
    selected = settings or EdgeSettings()
    if session_factory is None:
        engine_override, session_factory = create_session_factory(selected.database_url)
    database_engine = engine_override
    github_client = github or GitHubAppClient(
        selected.github_app_id,
        selected.github_app_private_key,
    )
    oauth_client = oauth or GitHubOAuthClient(
        selected.github_oauth_client_id,
        selected.github_oauth_client_secret,
        selected.github_oauth_redirect_uri,
    )
    snapshot_store = snapshots or FilesystemSnapshotStore(
        selected.snapshot_root, selected.b2_draft_bucket
    )
    workflow_client = workflow or HttpWorkflowClient(selected.workflow_base_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        configure_logging("edge-service", selected.environment, selected.log_level)
        yield
        if database_engine is not None:
            await database_engine.dispose()

    app = FastAPI(
        title="Oryn Edge API",
        version="1.0.0",
        description="Public reviewer and GitHub ingress API for Oryn.",
        lifespan=lifespan,
    )
    app.state.settings = selected
    app.state.session_factory = session_factory
    app.state.github_webhooks = GitHubWebhookService(
        session_factory,
        selected,
        github_client,
        snapshot_store,
    )
    app.state.oauth = oauth_client
    app.state.oauth_state = OAuthStateCodec(
        selected.session_secret, selected.oauth_state_ttl_seconds
    )
    app.state.sessions = SessionManager(
        session_factory,
        selected.session_secret,
        selected.session_ttl_seconds,
        selected.reviewers,
    )
    app.state.workflow = workflow_client
    app.state.artifact_access = artifact_access or DevelopmentArtifactAccess()

    app.include_router(github_webhook_router)
    app.include_router(auth_router)
    app.include_router(projects_router)
    app.include_router(runs_router)

    @app.middleware("http")
    async def request_identity(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or new_ulid()
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        return response

    @app.exception_handler(EdgeError)
    async def edge_error(request: Request, exc: EdgeError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={
                "type": f"https://oryn.dev/problems/{exc.code.lower().replace('_', '-')}",
                "title": exc.code.replace("_", " ").title(),
                "status": exc.status,
                "code": exc.code,
                "detail": exc.detail,
                "request_id": getattr(request.state, "request_id", "unknown"),
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "type": "https://oryn.dev/problems/invalid-request",
                "title": "Invalid request",
                "status": 422,
                "code": "INVALID_REQUEST",
                "detail": "The request did not match the frozen API contract.",
                "request_id": getattr(request.state, "request_id", "unknown"),
            },
        )

    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def ready() -> JSONResponse:
        async def database_check() -> None:
            async with session_factory() as session:
                await session.execute(text("SELECT 1"))

        result = await check_readiness(
            {"database": database_check, "workflow": workflow_client.ready}
        )
        return JSONResponse(
            status_code=200 if result.ready else 503,
            content={"ready": result.ready, "checks": result.checks},
        )

    return app


app = create_app()


async def run_relay(settings: EdgeSettings) -> None:
    _, sessions = create_session_factory(settings.database_url)
    connection = RabbitConnection(RabbitConnectionSettings(settings.rabbitmq_url))
    relay = OutboxRelay(sessions, OutboxEvent, AioPikaPublisher(connection))
    try:
        while True:
            published = await relay.relay_once()
            await asyncio.sleep(0.1 if published else 1.0)
    finally:
        await connection.close()


def cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("process", choices=["api", "relay"])
    args = parser.parse_args()
    settings = EdgeSettings()
    if args.process == "api":
        uvicorn.run("oryn_edge.main:app", host="0.0.0.0", port=8080)
    else:
        asyncio.run(run_relay(settings))


if __name__ == "__main__":
    cli()

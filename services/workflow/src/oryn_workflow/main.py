"""Workflow API and worker process entrypoints."""

import argparse
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import structlog
import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from oryn_contracts.values import StrictModel
from oryn_platform.health import check_readiness
from oryn_platform.messaging import (
    AioPikaPublisher,
    RabbitConnection,
    RabbitConnectionSettings,
    ValidatingConsumer,
    declare_topology,
)
from oryn_platform.observability import configure_logging
from oryn_platform.outbox import OutboxRelay
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from oryn_workflow.api.internal import build_internal_router
from oryn_workflow.config import WorkflowSettings
from oryn_workflow.domain.exceptions import WorkflowError
from oryn_workflow.domain.policies import WorkflowPolicy
from oryn_workflow.persistence import OutboxEvent, create_session_factory
from oryn_workflow.services import WorkflowEngine


def create_app(
    *,
    settings: WorkflowSettings | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    engine_override: AsyncEngine | None = None,
) -> FastAPI:
    selected = settings or WorkflowSettings()
    if session_factory is None:
        engine_override, session_factory = create_session_factory(selected.database_url)
    database_engine = engine_override
    workflow_engine = WorkflowEngine(session_factory, WorkflowPolicy.from_settings(selected))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        configure_logging("workflow-service", selected.environment, selected.log_level)
        yield
        if database_engine is not None:
            await database_engine.dispose()

    app = FastAPI(title="Oryn Workflow Service", version="1.0.0", lifespan=lifespan)
    app.include_router(build_internal_router(session_factory, workflow_engine))
    app.state.session_factory = session_factory
    app.state.workflow_engine = workflow_engine

    @app.exception_handler(WorkflowError)
    async def workflow_error(request: Request, exc: WorkflowError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={
                "type": f"https://oryn.dev/problems/{exc.code.lower().replace('_', '-')}",
                "title": exc.code.replace("_", " ").title(),
                "status": exc.status,
                "code": exc.code,
                "detail": exc.detail,
                "request_id": request.headers.get("x-request-id", "unknown"),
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
                "request_id": request.headers.get("x-request-id", "unknown"),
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

        result = await check_readiness({"database": database_check})
        return JSONResponse(
            status_code=200 if result.ready else 503,
            content={"ready": result.ready, "checks": result.checks},
        )

    return app


app = create_app()


async def run_consumer(settings: WorkflowSettings) -> None:
    _, sessions = create_session_factory(settings.database_url)
    workflow_engine = WorkflowEngine(sessions, WorkflowPolicy.from_settings(settings))
    connection = RabbitConnection(RabbitConnectionSettings(settings.rabbitmq_url))
    broker = await connection.connect()
    channel = await broker.channel()
    await channel.set_qos(prefetch_count=16)
    topology = await declare_topology(channel, owner_dlq="oryn.dlq.workflow")

    async def handler(envelope: Any, payload: StrictModel) -> None:
        await workflow_engine.handle(envelope, payload)

    consumer = ValidatingConsumer(topology.queues["oryn.events.workflow"], handler)
    try:
        await consumer.run()
    finally:
        await connection.close()


async def run_relay(settings: WorkflowSettings) -> None:
    _, sessions = create_session_factory(settings.database_url)
    connection = RabbitConnection(RabbitConnectionSettings(settings.rabbitmq_url))
    relay = OutboxRelay(sessions, OutboxEvent, AioPikaPublisher(connection))
    try:
        while True:
            published = await relay.relay_once()
            await asyncio.sleep(0.1 if published else 1.0)
    finally:
        await connection.close()


async def run_reconcile(settings: WorkflowSettings) -> None:
    _, sessions = create_session_factory(settings.database_url)
    engine = WorkflowEngine(sessions, WorkflowPolicy.from_settings(settings))
    stuck = await engine.reconcile_stuck_runs()
    structlog.get_logger().info("workflow_reconciliation", stuck_run_ids=stuck, count=len(stuck))


def cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("process", choices=["api", "consumer", "relay", "reconcile"])
    args = parser.parse_args()
    settings = WorkflowSettings()
    if args.process == "api":
        uvicorn.run("oryn_workflow.main:app", host="0.0.0.0", port=8081)
    elif args.process == "consumer":
        asyncio.run(run_consumer(settings))
    elif args.process == "relay":
        asyncio.run(run_relay(settings))
    else:
        asyncio.run(run_reconcile(settings))


if __name__ == "__main__":
    cli()

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient
from oryn_contracts import RunState
from oryn_contracts.http import RunPage, RunView, StateVersionRequest, VerificationView
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from oryn_edge.config import EdgeSettings
from oryn_edge.main import create_app
from oryn_edge.persistence import Base


class FakeGit:
    async def get_tag_ref(
        self, repository_full_name: str, tag_name: str, installation_id: int
    ) -> tuple[str, str]:
        return "commit", "c" * 40

    async def get_tag_object(
        self, repository_full_name: str, object_sha: str, installation_id: int
    ) -> tuple[str, str]:
        return "commit", "c" * 40


class FakeOAuth:
    async def exchange_code(self, code: str) -> str:
        return "access-token"

    async def current_user(self, access_token: str) -> tuple[int, str]:
        return 1, "reviewer"


class FakeSnapshots:
    async def put(self, delivery_id: str, body: bytes) -> str:
        return f"b2://draft/ingress/{delivery_id}/release.json"


def run_view() -> RunView:
    return RunView(
        id="01J00000000000000000000000",
        project_id="01900000-0000-7000-8000-000000000000",
        repository_full_name="owner/repository",
        github_release_id=2,
        tag_name="v1",
        commit_sha="c" * 40,
        state=RunState.AWAITING_APPROVAL,
        state_version=7,
        policy_version="demo-v1",
        progress={"completed_steps": 1, "total_steps": 2},
        steps=[],
        artifacts=[],
        candidate_manifest=None,
        candidate_payload_sha256="a" * 64,
        final_manifest=None,
        approval=None,
        failure=None,
        estimated_cost_microusd=10,
        actual_cost_microusd=5,
        publication=None,
        notification=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


class FakeWorkflow:
    def __init__(self) -> None:
        self.actions: list[tuple[str, str, dict[str, Any], str, str]] = []

    async def list_runs(self, params: dict[str, Any]) -> RunPage:
        return RunPage(items=[run_view()], next_cursor=None)

    async def get_run(self, run_id: str) -> RunView:
        return run_view()

    async def artifacts(self, run_id: str) -> list[dict[str, Any]]:
        return []

    async def action(
        self,
        run_id: str,
        action: str,
        body: dict[str, Any],
        idempotency_key: str,
        reviewer_id: str,
    ) -> RunView:
        self.actions.append((run_id, action, body, idempotency_key, reviewer_id))
        return run_view()

    async def verify(self, run_id: str, body: StateVersionRequest) -> VerificationView:
        return VerificationView(
            operation_id="01J00000000000000000000001",
            run_id=run_id,
            status="REQUESTED",
        )

    async def public_key(self, key_id: str) -> str:
        return "-----BEGIN PUBLIC KEY-----\ntest\n-----END PUBLIC KEY-----"

    async def ready(self) -> None:
        return None


async def test_public_api_requires_session_and_csrf(tmp_path: Path) -> None:
    database = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with database.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(database, expire_on_commit=False)
    workflow = FakeWorkflow()
    settings = EdgeSettings(
        EDGE_DATABASE_URL="sqlite+aiosqlite:///:memory:",
        GITHUB_WEBHOOK_SECRET="test-secret",
        ORYN_SESSION_SECRET="x" * 32,
        ORYN_REVIEWER_ALLOWLIST="reviewer",
        ORYN_SNAPSHOT_ROOT=tmp_path,
        ORYN_COOKIE_SECURE=False,
    )
    app = create_app(
        settings=settings,
        session_factory=sessions,
        engine_override=database,
        github=FakeGit(),
        oauth=FakeOAuth(),
        snapshots=FakeSnapshots(),
        workflow=workflow,
    )
    tokens = await app.state.sessions.create(1, "reviewer")
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        unauthenticated = await client.get("/v1/runs")
        assert unauthenticated.status_code == 401
        client.cookies.set("oryn_session", tokens.session)
        listed = await client.get("/v1/runs")
        assert listed.status_code == 200
        no_csrf = await client.post(
            "/v1/runs/01J00000000000000000000000/approve",
            headers={"Idempotency-Key": "approve-1"},
            json={"state_version": 7, "candidate_payload_sha256": "a" * 64},
        )
        assert no_csrf.status_code == 403
        approved = await client.post(
            "/v1/runs/01J00000000000000000000000/approve",
            headers={
                "Idempotency-Key": "approve-1",
                "X-CSRF-Token": tokens.csrf,
            },
            json={"state_version": 7, "candidate_payload_sha256": "a" * 64},
        )
        assert approved.status_code == 202
        assert workflow.actions[0][1] == "approve"
    await database.dispose()

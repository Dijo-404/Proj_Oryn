"""Typed HTTP adapter to Workflow; Edge never reads Workflow's schema."""

from typing import Any, Protocol

import httpx
from oryn_contracts.http import (
    RunPage,
    RunView,
    StateVersionRequest,
    VerificationView,
)

from oryn_edge.services.errors import EdgeError


class WorkflowClient(Protocol):
    async def list_runs(self, params: dict[str, Any]) -> RunPage: ...

    async def get_run(self, run_id: str) -> RunView: ...

    async def artifacts(self, run_id: str) -> list[dict[str, Any]]: ...

    async def action(
        self,
        run_id: str,
        action: str,
        body: dict[str, Any],
        idempotency_key: str,
        reviewer_id: str,
    ) -> RunView: ...

    async def verify(self, run_id: str, body: StateVersionRequest) -> VerificationView: ...

    async def public_key(self, key_id: str) -> str: ...

    async def ready(self) -> None: ...


class HttpWorkflowClient:
    def __init__(
        self,
        base_url: str,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.client = client or httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(3.0),
        )

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = await self.client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise EdgeError(
                "WORKFLOW_UNAVAILABLE",
                "The Workflow Service is temporarily unavailable.",
                503,
            ) from exc
        if response.status_code >= 400:
            try:
                problem = response.json()
                code = str(problem.get("code", "WORKFLOW_ERROR"))
                detail = str(problem.get("detail", "Workflow rejected the request."))
            except ValueError:
                code = "WORKFLOW_ERROR"
                detail = "Workflow rejected the request."
            raise EdgeError(code, detail, response.status_code)
        return response

    async def list_runs(self, params: dict[str, Any]) -> RunPage:
        response = await self._request("GET", "/internal/v1/runs", params=params)
        return RunPage.model_validate_json(response.content)

    async def get_run(self, run_id: str) -> RunView:
        response = await self._request("GET", f"/internal/v1/runs/{run_id}")
        return RunView.model_validate_json(response.content)

    async def artifacts(self, run_id: str) -> list[dict[str, Any]]:
        response = await self._request("GET", f"/internal/v1/runs/{run_id}/artifacts")
        value: list[dict[str, Any]] = response.json()
        return value

    async def action(
        self,
        run_id: str,
        action: str,
        body: dict[str, Any],
        idempotency_key: str,
        reviewer_id: str,
    ) -> RunView:
        response = await self._request(
            "POST",
            f"/internal/v1/runs/{run_id}/{action}",
            json=body,
            headers={
                "Idempotency-Key": idempotency_key,
                "X-Reviewer-Id": reviewer_id,
            },
        )
        return RunView.model_validate_json(response.content)

    async def verify(self, run_id: str, body: StateVersionRequest) -> VerificationView:
        response = await self._request(
            "POST",
            f"/internal/v1/runs/{run_id}/verify",
            json=body.model_dump(mode="json"),
        )
        return VerificationView.model_validate_json(response.content)

    async def public_key(self, key_id: str) -> str:
        response = await self._request("GET", f"/internal/v1/public-keys/{key_id}")
        return response.text

    async def ready(self) -> None:
        response = await self._request("GET", "/health/ready")
        if not response.json().get("ready", False):
            raise RuntimeError("Workflow is not ready")

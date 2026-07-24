"""Internet-facing GitHub webhook route."""

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from oryn_edge.services.webhooks import GitHubWebhookService, WebhookHeaders

router = APIRouter(tags=["webhooks"])


@router.post("/webhooks/github", status_code=status.HTTP_202_ACCEPTED)
async def github_webhook(request: Request) -> JSONResponse:
    service: GitHubWebhookService = request.app.state.github_webhooks
    result = await service.ingest(
        await request.body(),
        WebhookHeaders(
            signature=request.headers.get("X-Hub-Signature-256"),
            delivery_id=request.headers.get("X-GitHub-Delivery"),
            event_name=request.headers.get("X-GitHub-Event"),
            traceparent=request.headers.get("traceparent"),
        ),
    )
    return JSONResponse(
        status_code=202,
        content={"status": result.status, "duplicate": result.duplicate},
    )

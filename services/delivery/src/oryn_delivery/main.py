from fastapi import FastAPI

from .api.webhooks_b2 import router
from .config import Settings

settings = Settings()
app = FastAPI(title="Oryn Delivery", docs_url=None, redoc_url=None)
queued_events: list[dict] = []
app.include_router(router(settings.b2_event_signing_secret, queued_events.append, set()))


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def ready() -> dict[str, str]:
    return {"status": "ok"}

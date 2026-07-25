from fastapi import FastAPI

app = FastAPI(title="Oryn Provenance", docs_url=None, redoc_url=None)


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def ready() -> dict[str, str]:
    # Dependency probes are injected by the runtime adapter; never expose secrets here.
    return {"status": "ok"}

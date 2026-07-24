"""Write a deterministic OpenAPI document for Plan 3 client generation."""

import json
from pathlib import Path

from .main import app


def export(destination: Path) -> None:
    destination.write_text(
        json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    export(Path(__file__).resolve().parents[2] / "openapi.json")

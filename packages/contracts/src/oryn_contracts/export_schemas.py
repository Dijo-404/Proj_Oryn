"""Deterministically export the checked-in JSON Schemas."""

import json
from pathlib import Path

from pydantic import BaseModel

from .envelope import MessageEnvelope
from .events import (
    AssemblyCompletedData,
    AssemblyFailedData,
    AssemblyRequestedData,
    GenerationCompletedData,
    GenerationFailedData,
    GenerationRequestedData,
    NotificationCompletedData,
    ProvenanceFinalizedData,
    ProvenanceFinalizeFailedData,
    ProvenanceFinalizeRequestedData,
    ProvenancePreparedData,
    ProvenancePrepareFailedData,
    ProvenancePrepareRequestedData,
    PublicationCompletedData,
    PublicationFailedData,
    PublicationRequestedData,
    ReleaseDetectedData,
    RunDecisionData,
)
from .values import ArtifactRef, FailureData

SCHEMA_MODELS: dict[str, type[BaseModel]] = {
    "envelope.v1.schema.json": MessageEnvelope,
    "artifact-ref.v1.schema.json": ArtifactRef,
    "failure-data.v1.schema.json": FailureData,
    "release.detected.v1.schema.json": ReleaseDetectedData,
    "generation.requested.v1.schema.json": GenerationRequestedData,
    "generation.completed.v1.schema.json": GenerationCompletedData,
    "generation.failed.v1.schema.json": GenerationFailedData,
    "assembly.requested.v1.schema.json": AssemblyRequestedData,
    "assembly.completed.v1.schema.json": AssemblyCompletedData,
    "assembly.failed.v1.schema.json": AssemblyFailedData,
    "provenance.prepare.requested.v1.schema.json": ProvenancePrepareRequestedData,
    "provenance.prepared.v1.schema.json": ProvenancePreparedData,
    "provenance.prepare.failed.v1.schema.json": ProvenancePrepareFailedData,
    "run.decision.v1.schema.json": RunDecisionData,
    "provenance.finalize.requested.v1.schema.json": ProvenanceFinalizeRequestedData,
    "provenance.finalized.v1.schema.json": ProvenanceFinalizedData,
    "provenance.finalize.failed.v1.schema.json": ProvenanceFinalizeFailedData,
    "publication.requested.v1.schema.json": PublicationRequestedData,
    "publication.completed.v1.schema.json": PublicationCompletedData,
    "publication.failed.v1.schema.json": PublicationFailedData,
    "notification.completed.v1.schema.json": NotificationCompletedData,
}


def export_schemas(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for filename, model in SCHEMA_MODELS.items():
        schema = model.model_json_schema(mode="validation")
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["$id"] = f"https://oryn.dev/schemas/v1/{filename}"
        output = json.dumps(schema, indent=2, sort_keys=True) + "\n"
        (destination / filename).write_text(output, encoding="utf-8")


if __name__ == "__main__":
    export_schemas(Path(__file__).resolve().parents[2] / "schemas")

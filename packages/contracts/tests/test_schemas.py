import json
from pathlib import Path

from jsonschema import Draft202012Validator

from oryn_contracts.export_schemas import SCHEMA_MODELS

SCHEMA_DIR = Path(__file__).parents[1] / "schemas"


def test_every_exported_schema_is_checked_in_and_valid() -> None:
    assert {path.name for path in SCHEMA_DIR.glob("*.json")} == set(SCHEMA_MODELS)
    for path in SCHEMA_DIR.glob("*.json"):
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)


def test_checked_in_schemas_match_models() -> None:
    for filename, model in SCHEMA_MODELS.items():
        checked_in = json.loads((SCHEMA_DIR / filename).read_text(encoding="utf-8"))
        generated = model.model_json_schema(mode="validation")
        generated["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        generated["$id"] = f"https://oryn.dev/schemas/v1/{filename}"
        assert checked_in == generated

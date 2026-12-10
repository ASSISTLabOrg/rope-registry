import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = REPO_ROOT / "schemas"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"


# Loads a JSON file as UTF-8.
def _load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


# Envelope schema.
@pytest.fixture(scope="module")
def envelope_schema():
    return _load_json(SCHEMAS_DIR / "manifest-envelope.schema.json")


# stacked_ensemble kind schema.
@pytest.fixture(scope="module")
def kind_schema():
    return _load_json(SCHEMAS_DIR / "kinds" / "stacked_ensemble.schema.json")


# v2 manifests (discrete-only, mixed, augmented) validate against envelope and kind schemas.
@pytest.mark.parametrize("fixture", [
    "valid_manifest_v2_discrete.json", "valid_manifest_ode.json", "valid_manifest_ode_augmented.json",
])
def test_valid_v2_manifests_validate(envelope_schema, kind_schema, fixture):
    manifest = _load_json(FIXTURES_DIR / fixture)
    assert manifest["schema_version"] == 2
    Draft202012Validator(envelope_schema).validate(manifest)
    Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])


# Malformed member shapes fail the kind schema.
@pytest.mark.parametrize("fixture", [
    "invalid_ode_bad_time_unit.json",
    "invalid_ode_missing_time_unit.json",
    "invalid_v2_member_missing_rollout.json",
    "invalid_v2_member_missing_dynamics.json",
])
def test_invalid_member_shapes_fail_kind_schema(kind_schema, fixture):
    manifest = _load_json(FIXTURES_DIR / fixture)
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])


# Cross-field rules the schema cannot express; consumers (C++ loader, rope-dev-tools validator) must reject these.
@pytest.mark.parametrize("fixture", [
    "invalid_ode_schema_v1.json",
    "invalid_ode_state_dim_below_latent.json",
])
def test_cross_field_member_fixtures_are_schema_valid(envelope_schema, kind_schema, fixture):
    manifest = _load_json(FIXTURES_DIR / fixture)
    Draft202012Validator(envelope_schema).validate(manifest)
    Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])


# A discrete member may not carry continuous-only fields.
def test_discrete_member_rejects_time_unit(kind_schema):
    block = _load_json(FIXTURES_DIR / "valid_manifest_v2_discrete.json")["stacked_ensemble"]
    block["base_models"][0]["time_unit_hours"] = 1.0
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(block)


# A v1-shaped member may not carry a rollout block without dynamics.
def test_rollout_without_dynamics_rejected(kind_schema):
    block = _load_json(FIXTURES_DIR / "valid_manifest.json")["stacked_ensemble"]
    block["base_models"][1]["rollout"] = {"kind": "sliding_window", "params": {}}
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(block)


# The rollout block itself rejects unknown keys.
def test_rollout_block_rejects_unknown_keys(kind_schema):
    block = _load_json(FIXTURES_DIR / "valid_manifest_v2_discrete.json")["stacked_ensemble"]
    block["base_models"][0]["rollout"]["extra"] = 1
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(block)

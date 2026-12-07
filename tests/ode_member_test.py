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


# Continuous-member manifests validate against envelope and kind schemas.
@pytest.mark.parametrize("fixture", ["valid_manifest_ode.json", "valid_manifest_ode_augmented.json"])
def test_valid_ode_manifests_validate(envelope_schema, kind_schema, fixture):
    manifest = _load_json(FIXTURES_DIR / fixture)
    assert manifest["schema_version"] == 2
    Draft202012Validator(envelope_schema).validate(manifest)
    Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])


# Malformed continuous members fail the kind schema.
@pytest.mark.parametrize("fixture", [
    "invalid_ode_missing_integrator.json",
    "invalid_ode_bad_method.json",
    "invalid_ode_bad_time_unit.json",
    "invalid_ode_missing_driver_interpolation.json",
])
def test_invalid_ode_members_fail_kind_schema(kind_schema, fixture):
    manifest = _load_json(FIXTURES_DIR / fixture)
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])


# Cross-field rules the schema cannot express; consumers (C++ loader, rope-dev-tools validator) must reject these.
@pytest.mark.parametrize("fixture", [
    "invalid_ode_schema_v1.json",
    "invalid_ode_state_dim_below_latent.json",
])
def test_cross_field_ode_fixtures_are_schema_valid(envelope_schema, kind_schema, fixture):
    manifest = _load_json(FIXTURES_DIR / fixture)
    Draft202012Validator(envelope_schema).validate(manifest)
    Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])


# A discrete member may not carry continuous-only fields.
def test_discrete_member_rejects_integrator(kind_schema):
    block = _load_json(FIXTURES_DIR / "valid_manifest.json")["stacked_ensemble"]
    block["base_models"][0]["integrator"] = {"method": "rk4", "substeps": 1}
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(block)


# An explicit dynamics: discrete is accepted.
def test_explicit_discrete_dynamics_accepted(kind_schema):
    block = _load_json(FIXTURES_DIR / "valid_manifest.json")["stacked_ensemble"]
    block["base_models"][0]["dynamics"] = "discrete"
    Draft202012Validator(kind_schema).validate(block)

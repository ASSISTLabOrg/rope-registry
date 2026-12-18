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


# model_kinds.json contents.
@pytest.fixture(scope="module")
def model_kinds():
    return _load_json(REPO_ROOT / "model_kinds.json")


# stacked_ensemble kind schema.
@pytest.fixture(scope="module")
def kind_schema():
    return _load_json(SCHEMAS_DIR / "kinds" / "stacked_ensemble.schema.json")


# Reference check of step 6 plus the dynamics rules: every error for a v2 manifest's model blocks.
def _model_errors(manifest: dict, model_kinds: list) -> list[str]:
    by_kind = {e["kind"]: e for e in model_kinds}
    block = manifest["stacked_ensemble"]
    targets = [(f"base_models[{i}]", bm, bm.get("dynamics")) for i, bm in enumerate(block["base_models"])]
    targets.append(("meta_model", block["meta_model"], "discrete"))
    errors = []
    for at, owner, dynamics in targets:
        if "model" not in owner:
            continue
        kind = owner["model"]["kind"]
        entry = by_kind.get(kind)
        if entry is None:
            errors.append(f"{at}: unknown model kind {kind}")
            continue
        schema = _load_json(REPO_ROOT / entry["schema"])
        errors += [f"{at}: {e.message}" for e in Draft202012Validator(schema).iter_errors(owner["model"]["params"])]
        if dynamics not in entry["dynamics"]:
            errors.append(f"{at}: {kind} does not support {dynamics}")
    return errors


# model_kinds.json entries have the expected keys, valid dynamics lists, and existing schemas.
def test_model_kinds_json_shape(model_kinds):
    assert isinstance(model_kinds, list) and model_kinds
    for entry in model_kinds:
        assert set(entry) == {"kind", "schema", "dynamics", "status"}
        assert entry["dynamics"] and set(entry["dynamics"]) <= {"discrete", "continuous"}
        assert len(entry["dynamics"]) == len(set(entry["dynamics"]))
        assert (REPO_ROOT / entry["schema"]).is_file()


# Kind names are unique.
def test_model_kinds_unique(model_kinds):
    names = [e["kind"] for e in model_kinds]
    assert len(names) == len(set(names))


# Every model params schema is legal and its examples validate.
def test_model_schemas_legal_and_examples_validate(model_kinds):
    for entry in model_kinds:
        schema = _load_json(REPO_ROOT / entry["schema"])
        Draft202012Validator.check_schema(schema)
        for example in schema["examples"]:
            Draft202012Validator(schema).validate(example)


# Valid v2 fixtures resolve every member and meta model block with no errors.
@pytest.mark.parametrize("fixture", [
    "valid_manifest_v2_discrete.json", "valid_manifest_ode.json", "valid_manifest_ode_augmented.json",
    "valid_manifest_sindy.json",
])
def test_valid_fixtures_resolve_models(model_kinds, fixture):
    assert _model_errors(_load_json(FIXTURES_DIR / fixture), model_kinds) == []


# Model-level invalid fixtures pass the kind schema but fail exactly the rule they are named for.
@pytest.mark.parametrize("fixture, fragment", [
    ("invalid_model_unknown_kind.json", "base_models[1]: unknown model kind sindy_library"),
    ("invalid_model_bad_params.json", "base_models[0]: 'backend' is a required property"),
    ("invalid_model_meta_bad_params.json", "meta_model: 'tensorrt' is not one of"),
    ("invalid_model_sindy_discrete.json", "base_models[0]: sindy does not support discrete"),
    ("invalid_model_sindy_bad_params.json", "base_models[2]: Additional properties are not allowed ('backend'"),
])
def test_invalid_model_fixtures_fail(model_kinds, kind_schema, fixture, fragment):
    manifest = _load_json(FIXTURES_DIR / fixture)
    Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])
    errors = _model_errors(manifest, model_kinds)
    assert any(fragment in e for e in errors), errors


# Malformed v2 member/meta shapes fail the kind schema.
@pytest.mark.parametrize("fixture", [
    "invalid_v2_member_missing_model.json",
    "invalid_v2_member_flat_file.json",
])
def test_invalid_model_shapes_fail_kind_schema(kind_schema, fixture):
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(_load_json(FIXTURES_DIR / fixture)["stacked_ensemble"])


# A flat meta_model in a v2 manifest is schema-valid (v1 branch); consumers must reject it by schema_version.
def test_v2_flat_meta_model_is_cross_field(kind_schema):
    manifest = _load_json(FIXTURES_DIR / "invalid_v2_meta_model_flat.json")
    assert manifest["schema_version"] == 2
    Draft202012Validator(kind_schema).validate(manifest["stacked_ensemble"])


# The model block rejects unknown keys.
def test_model_block_rejects_unknown_keys(kind_schema):
    block = _load_json(FIXTURES_DIR / "valid_manifest_v2_discrete.json")["stacked_ensemble"]
    block["base_models"][0]["model"]["extra"] = 1
    with pytest.raises(ValidationError):
        Draft202012Validator(kind_schema).validate(block)

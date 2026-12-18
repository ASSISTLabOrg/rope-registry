import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "artifacts" / "sindy.schema.json"
ARTIFACTS_DIR = REPO_ROOT / "tests" / "fixtures" / "artifacts"


# Loads a JSON file as UTF-8.
def _load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


# rope-sindy artifact schema.
@pytest.fixture(scope="module")
def schema():
    return _load_json(SCHEMA_PATH)


# Reference check of the cross-field rules the artifact schema cannot express.
def _cross_field_errors(a: dict) -> list[str]:
    errors = []
    n_in, n_terms, p = len(a["inputs"]), len(a["terms"]), a["state_dim"]
    expected_state = [f"z{i}" for i in range(p)]
    if a["inputs"][:p] != expected_state:
        errors.append(f"inputs must start with {expected_state}")
    for t, term in enumerate(a["terms"]):
        for f in term["factors"]:
            if f["input"] >= n_in:
                errors.append(f"terms[{t}] input {f['input']} out of range")
    seen = set()
    for c, (term, out, _) in enumerate(a["coefficients"]):
        if term >= n_terms:
            errors.append(f"coefficients[{c}] term {term} out of range")
        if out >= p:
            errors.append(f"coefficients[{c}] output {out} out of range")
        if (term, out) in seen:
            errors.append(f"coefficients[{c}] duplicates ({term}, {out})")
        seen.add((term, out))
    return errors


# The artifact schema is legal and its examples pass schema and cross-field checks.
def test_schema_legal_and_examples_valid(schema):
    Draft202012Validator.check_schema(schema)
    for example in schema["examples"]:
        Draft202012Validator(schema).validate(example)
        assert _cross_field_errors(example) == []


# The valid artifact fixture passes everything.
def test_valid_artifact(schema):
    a = _load_json(ARTIFACTS_DIR / "valid_sindy.json")
    Draft202012Validator(schema).validate(a)
    assert _cross_field_errors(a) == []


# Shape-invalid artifacts fail the schema.
@pytest.mark.parametrize("fixture", [
    "invalid_sindy_bad_fn.json", "invalid_sindy_pow_zero.json", "invalid_sindy_bad_format_version.json",
])
def test_schema_invalid_artifacts(schema, fixture):
    with pytest.raises(ValidationError):
        Draft202012Validator(schema).validate(_load_json(ARTIFACTS_DIR / fixture))


# Cross-field-invalid artifacts pass the schema and fail exactly the rule they are named for.
@pytest.mark.parametrize("fixture, fragment", [
    ("invalid_sindy_input_out_of_range.json", "input 3 out of range"),
    ("invalid_sindy_output_out_of_range.json", "output 2 out of range"),
    ("invalid_sindy_term_out_of_range.json", "term 4 out of range"),
    ("invalid_sindy_duplicate_coeff.json", "duplicates (1, 0)"),
    ("invalid_sindy_bad_state_inputs.json", "inputs must start with"),
])
def test_cross_field_invalid_artifacts(schema, fixture, fragment):
    a = _load_json(ARTIFACTS_DIR / fixture)
    Draft202012Validator(schema).validate(a)
    errors = _cross_field_errors(a)
    assert any(fragment in e for e in errors), errors


# Every artifact fixture is covered by one of the tests above.
def test_every_artifact_fixture_is_covered():
    covered = {"valid_sindy.json", "invalid_sindy_bad_fn.json", "invalid_sindy_pow_zero.json",
               "invalid_sindy_bad_format_version.json", "invalid_sindy_input_out_of_range.json",
               "invalid_sindy_output_out_of_range.json", "invalid_sindy_term_out_of_range.json",
               "invalid_sindy_duplicate_coeff.json", "invalid_sindy_bad_state_inputs.json"}
    assert {p.name for p in ARTIFACTS_DIR.glob("*.json")} == covered

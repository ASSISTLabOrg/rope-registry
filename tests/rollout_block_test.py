import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = REPO_ROOT / "schemas"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"


# Loads a JSON file as UTF-8.
def _load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


# rollout_kinds.json contents.
@pytest.fixture(scope="module")
def rollout_kinds():
    return _load_json(REPO_ROOT / "rollout_kinds.json")


# Reference check of step 5 plus the accepts rule: every error for a manifest's member rollout blocks.
def _rollout_errors(manifest: dict, rollout_kinds: list) -> list[str]:
    by_kind = {e["kind"]: e for e in rollout_kinds}
    errors = []
    for i, bm in enumerate(manifest["stacked_ensemble"]["base_models"]):
        if "rollout" not in bm:
            continue
        kind = bm["rollout"]["kind"]
        entry = by_kind.get(kind)
        if entry is None:
            errors.append(f"[{i}] unknown rollout kind {kind}")
            continue
        schema = _load_json(REPO_ROOT / entry["schema"])
        errors += [f"[{i}] {e.message}" for e in Draft202012Validator(schema).iter_errors(bm["rollout"]["params"])]
        if entry["accepts"] != bm.get("dynamics"):
            errors.append(f"[{i}] {kind} accepts {entry['accepts']}, member is {bm.get('dynamics')}")
    return errors


# rollout_kinds.json entries have the expected keys and existing schemas.
def test_rollout_kinds_json_shape(rollout_kinds):
    assert isinstance(rollout_kinds, list) and rollout_kinds
    for entry in rollout_kinds:
        assert set(entry) == {"kind", "schema", "accepts", "status"}
        assert entry["accepts"] in ("discrete", "continuous")
        assert (REPO_ROOT / entry["schema"]).is_file()


# Kind names are unique.
def test_rollout_kinds_unique(rollout_kinds):
    names = [e["kind"] for e in rollout_kinds]
    assert len(names) == len(set(names))


# Every rollout params schema is legal and its examples validate.
def test_rollout_schemas_legal_and_examples_validate(rollout_kinds):
    for entry in rollout_kinds:
        schema = _load_json(REPO_ROOT / entry["schema"])
        Draft202012Validator.check_schema(schema)
        for example in schema["examples"]:
            Draft202012Validator(schema).validate(example)


# Valid v2 fixtures resolve every member's rollout with no errors.
@pytest.mark.parametrize("fixture", [
    "valid_manifest_v2_discrete.json", "valid_manifest_ode.json", "valid_manifest_ode_augmented.json",
])
def test_valid_fixtures_resolve_rollouts(rollout_kinds, fixture):
    assert _rollout_errors(_load_json(FIXTURES_DIR / fixture), rollout_kinds) == []


# Rollout-level invalid fixtures each fail exactly the rule they are named for.
@pytest.mark.parametrize("fixture, fragment", [
    ("invalid_rollout_incompatible.json", "accepts continuous, member is discrete"),
    ("invalid_rollout_unknown_kind.json", "unknown rollout kind"),
    ("invalid_rollout_bad_params.json", "dopri5"),
])
def test_invalid_rollout_fixtures_fail(rollout_kinds, fixture, fragment):
    errors = _rollout_errors(_load_json(FIXTURES_DIR / fixture), rollout_kinds)
    assert any(fragment in e for e in errors), errors

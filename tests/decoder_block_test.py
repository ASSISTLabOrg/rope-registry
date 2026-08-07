import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = REPO_ROOT / "schemas"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"


def _load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def decoder_kinds():
    return _load_json(REPO_ROOT / "decoder_kinds.json")


@pytest.fixture(scope="module")
def envelope_schema():
    return _load_json(SCHEMAS_DIR / "manifest-envelope.schema.json")


@pytest.fixture(scope="module")
def kind_schema():
    return _load_json(SCHEMAS_DIR / "kinds" / "stacked_ensemble.schema.json")


@pytest.fixture(scope="module")
def coae_schema():
    return _load_json(SCHEMAS_DIR / "decoder" / "coae.schema.json")


def _decoder_kind_schema(kind_name: str, decoder_kinds: list) -> dict:
    for entry in decoder_kinds:
        if entry["kind"] == kind_name:
            return _load_json(REPO_ROOT / entry["schema"])
    raise KeyError(f"unknown decoder kind: {kind_name}")


# ---------------------------------------------------------------------------
# decoder_kinds.json shape
# ---------------------------------------------------------------------------

def test_decoder_kinds_json_is_valid_array(decoder_kinds):
    assert isinstance(decoder_kinds, list)
    assert len(decoder_kinds) > 0
    for entry in decoder_kinds:
        assert set(entry.keys()) == {"kind", "schema", "status"}
        assert (REPO_ROOT / entry["schema"]).is_file()


def test_decoder_kinds_json_kinds_have_unique_names(decoder_kinds):
    names = [entry["kind"] for entry in decoder_kinds]
    assert len(names) == len(set(names))


# ---------------------------------------------------------------------------
# Schema legality + examples
# ---------------------------------------------------------------------------

def test_coae_schema_is_legal_jsonschema(coae_schema):
    Draft202012Validator.check_schema(coae_schema)


def test_coae_schema_examples_validate(coae_schema):
    validator = Draft202012Validator(coae_schema)
    for example in coae_schema["examples"]:
        validator.validate(example)


# ---------------------------------------------------------------------------
# Three-stage resolution: envelope -> manifest[kind] -> manifest.decoder.params
# ---------------------------------------------------------------------------

def test_valid_manifest_decoder_block_resolves_and_validates(envelope_schema, kind_schema, decoder_kinds):
    manifest = _load_json(FIXTURES_DIR / "valid_manifest.json")
    Draft202012Validator(envelope_schema).validate(manifest)

    kind_block = manifest["stacked_ensemble"]
    Draft202012Validator(kind_schema).validate(kind_block)

    decoder_block = manifest["decoder"]
    decoder_schema = _decoder_kind_schema(decoder_block["kind"], decoder_kinds)
    Draft202012Validator(decoder_schema).validate(decoder_block["params"])


def test_invalid_envelope_missing_decoder_fails(envelope_schema):
    manifest = _load_json(FIXTURES_DIR / "invalid_envelope_missing_decoder.json")
    with pytest.raises(ValidationError):
        Draft202012Validator(envelope_schema).validate(manifest)


def test_invalid_decoder_missing_stages_fails(coae_schema):
    manifest = _load_json(FIXTURES_DIR / "invalid_decoder_missing_stages.json")
    decoder_block = manifest["decoder"]
    with pytest.raises(ValidationError):
        Draft202012Validator(coae_schema).validate(decoder_block["params"])


def test_invalid_decoder_bad_kind_rejected(envelope_schema, decoder_kinds):
    manifest = _load_json(FIXTURES_DIR / "invalid_decoder_bad_kind.json")
    # Passes JSON Schema — "kind" is just a string at this level.
    Draft202012Validator(envelope_schema).validate(manifest)
    # Fails the pytest-level cross-check against decoder_kinds.json, same
    # situation as an unknown manifest.kind or ic.kind value.
    known_kinds = {entry["kind"] for entry in decoder_kinds}
    assert manifest["decoder"]["kind"] not in known_kinds

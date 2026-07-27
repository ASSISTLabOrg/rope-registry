import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def driver_registry():
    return _load_json(REPO_ROOT / "driver_registry.json")


def test_driver_registry_json_is_valid_array(driver_registry):
    assert isinstance(driver_registry, list)
    assert len(driver_registry) > 0
    for entry in driver_registry:
        assert set(entry.keys()) == {"name", "kind", "description"}
        assert entry["kind"] in {"raw", "derived"}
        assert entry["name"]
        assert entry["description"]


def test_driver_registry_json_names_are_unique(driver_registry):
    names = [entry["name"] for entry in driver_registry]
    assert len(names) == len(set(names))

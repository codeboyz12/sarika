import copy
from pathlib import Path

import pytest

from src.common.config import (
    GIT_COMMIT_ENV,
    ModuleInputs,
    ModuleOutputs,
    get_git_commit,
    load_config,
    parse_config,
)
from src.common.io_utils import write_json

# Example from architecture.md §7
EXAMPLE = {
    "run_id": "run_001",
    "seed": 42,
    "modules": {
        "M1": {"version": 1, "k_core": 5},
        "M3": {"version": 1, "layer2_model": "claude-opus-4-7"},
        "M5": {"version": 1, "batch_size": 50, "generator_model": "claude-opus-4-7"},
        "M6": {"version": 1, "judge_model": "claude-sonnet-4-6"},
    },
    "data_paths": {"raw": "/data/raw", "outputs": "/data/outputs", "cache": "/cache/llm"},
}


def _without(path: str) -> dict:
    """Copy of EXAMPLE with one field removed; path like 'seed' or 'data_paths.raw'."""
    data = copy.deepcopy(EXAMPLE)
    parts = path.split(".")
    target = data
    for part in parts[:-1]:
        target = target[part]
    del target[parts[-1]]
    return data


def test_load_example_config_from_file(tmp_path):
    path = tmp_path / "run_config.json"
    write_json(path, EXAMPLE)

    cfg = load_config(path)

    assert cfg.run_id == "run_001"
    assert cfg.seed == 42
    assert cfg.module("M1") == {"version": 1, "k_core": 5}
    assert cfg.path("outputs") == Path("/data/outputs")
    assert cfg.raw == EXAMPLE


@pytest.mark.parametrize("missing", ["run_id", "seed", "modules", "data_paths"])
def test_missing_top_level_field_names_the_field(missing):
    with pytest.raises(ValueError, match=f"'{missing}'"):
        parse_config(_without(missing))


@pytest.mark.parametrize("missing", ["raw", "outputs", "cache"])
def test_missing_data_path_names_the_field(missing):
    with pytest.raises(ValueError, match=f"data_paths.{missing}"):
        parse_config(_without(f"data_paths.{missing}"))


@pytest.mark.parametrize("bad_seed", ["42", 4.2, True, None])
def test_seed_must_be_integer(bad_seed):
    data = copy.deepcopy(EXAMPLE)
    data["seed"] = bad_seed

    with pytest.raises(ValueError, match="'seed'"):
        parse_config(data)


def test_unknown_module_raises_key_error():
    cfg = parse_config(EXAMPLE)

    with pytest.raises(KeyError, match="M9"):
        cfg.module("M9")


def test_git_commit_from_env(monkeypatch):
    monkeypatch.setenv(GIT_COMMIT_ENV, "abc1234")
    assert get_git_commit() == "abc1234"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_git_commit_unknown_when_not_set(monkeypatch, value):
    if value is None:
        monkeypatch.delenv(GIT_COMMIT_ENV, raising=False)
    else:
        monkeypatch.setenv(GIT_COMMIT_ENV, value)
    assert get_git_commit() == "unknown"


def test_module_io_types_defaults():
    assert ModuleInputs().upstream == {}
    out = ModuleOutputs(module_id="M1", output_dir=Path("/data/outputs/m1/v1"))
    assert out.files == []

"""Run configuration and the module interface types (architecture.md §7, §8).

Every parameter and path comes from run_config.json — modules must not hardcode them.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from src.common.io_utils import PathLike, read_json

REQUIRED_FIELDS = ("run_id", "seed", "modules", "data_paths")
REQUIRED_DATA_PATHS = ("raw", "outputs", "cache")
GIT_COMMIT_ENV = "SARIKA_GIT_COMMIT"


@dataclass(frozen=True)
class RunConfig:
    run_id: str
    seed: int
    modules: Dict[str, Dict[str, Any]]
    data_paths: Dict[str, str]
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)  # full original JSON, for provenance

    def module(self, name: str) -> Dict[str, Any]:
        """Return the config block of one module, e.g. config.module("M1")."""
        if name not in self.modules:
            raise KeyError(f"module {name!r} not found in run_config.modules")
        return self.modules[name]

    def path(self, name: str) -> Path:
        """Return one of data_paths ("raw", "outputs", "cache") as a Path."""
        return Path(self.data_paths[name])


@dataclass(frozen=True)
class ModuleInputs:
    """Output directories of upstream modules, keyed by module id (e.g. {"M1": Path(...)})."""
    upstream: Dict[str, Path] = field(default_factory=dict)


@dataclass(frozen=True)
class ModuleOutputs:
    """Where a module wrote its results."""
    module_id: str
    output_dir: Path
    files: List[str] = field(default_factory=list)


def parse_config(data: Dict[str, Any]) -> RunConfig:
    """Validate a config dict and build a RunConfig. Raises ValueError naming the bad field."""
    for name in REQUIRED_FIELDS:
        if name not in data:
            raise ValueError(f"run_config is missing required field {name!r}")

    seed = data["seed"]
    # bool is a subclass of int in Python, so reject it explicitly
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError(f"run_config field 'seed' must be an integer, got {seed!r}")
    if not isinstance(data["modules"], dict):
        raise ValueError("run_config field 'modules' must be an object")
    if not isinstance(data["data_paths"], dict):
        raise ValueError("run_config field 'data_paths' must be an object")
    for name in REQUIRED_DATA_PATHS:
        if name not in data["data_paths"]:
            raise ValueError(f"run_config is missing required field 'data_paths.{name}'")

    return RunConfig(
        run_id=str(data["run_id"]),
        seed=seed,
        modules=data["modules"],
        data_paths=data["data_paths"],
        raw=data,
    )


def load_config(path: PathLike) -> RunConfig:
    return parse_config(read_json(path))


def get_git_commit() -> str:
    """Commit hash of the code being run.

    The container has no .git directory, so the host passes it in:
        docker run -e SARIKA_GIT_COMMIT="$(git rev-parse --short HEAD)" ...
    """
    return os.environ.get(GIT_COMMIT_ENV, "").strip() or "unknown"

"""File I/O helpers shared by all modules.

- iter_jsonl: stream records from .jsonl or .jsonl.gz without loading the whole file.
- write_json: atomic write (temp file + os.replace) so a crash never leaves a
  half-written output file behind.
"""
import gzip
import json
import os
from pathlib import Path
from typing import Any, Iterator, Union

PathLike = Union[str, Path]


def ensure_dir(path: PathLike) -> Path:
    """Create the directory (and parents) if missing. Returns it as a Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _open_text(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, "r", encoding="utf-8")


def iter_jsonl(path: PathLike) -> Iterator[dict]:
    """Yield one parsed JSON object per non-blank line.

    Supports plain `.jsonl` and gzip-compressed `.jsonl.gz`.
    Raises ValueError with the file name and line number on malformed JSON.
    """
    p = Path(path)
    with _open_text(p) as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{p}: invalid JSON on line {line_no}: {e.msg}") from e


def read_json(path: PathLike) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: PathLike, obj: Any) -> None:
    """Write obj as UTF-8 JSON atomically.

    The data is written to `<path>.tmp` first, then moved over `path` with
    os.replace, which is atomic on the same filesystem.
    """
    p = Path(path)
    ensure_dir(p.parent)
    tmp = p.with_name(p.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink()

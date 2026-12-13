"""Keep only the in-scope items from one Amazon metadata file (design.md §4.1).

    python -m src.m2_factsheet.extract --config /app/run_config.json --category Electronics

Writes to {outputs}/m2/extract_m1v{n}/:
    {category}.jsonl.gz     metadata lines of items in M1's items_in_scope.json
    {category}.stats.json   counts; written last, so its presence means "done"

A finished category is skipped without reading the raw file again, so the raw
file can be deleted afterwards to save disk space.
"""
import argparse
import gzip
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Set

from src.common.config import RunConfig, load_config
from src.common.io_utils import ensure_dir, iter_jsonl, read_json, write_json

RAW_SUBDIR = "amazon_meta_2023"
ITEM_KEY = "parent_asin"  # Amazon metadata is keyed by parent_asin only
DROPPED_KEYS = ("images", "videos", "bought_together")  # large, and not used in fact sheets


def extract_category(meta_path: Path, scope: Set[str], out_path: Path) -> Dict[str, int]:
    """Copy metadata of the items in `scope` to out_path (.jsonl.gz) and return the counts.

    The first line wins if a parent_asin appears more than once. On any error
    (for example a truncated gzip) no output file is left behind.
    """
    found: Set[str] = set()
    total = duplicates = 0
    ensure_dir(out_path.parent)
    tmp = out_path.with_name(out_path.name + ".tmp")
    try:
        # filename="" and mtime=0 keep the gzip header constant: same input -> same bytes
        with open(tmp, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as out:
            for record in iter_jsonl(meta_path):
                total += 1
                asin = record.get(ITEM_KEY)
                if asin not in scope:
                    continue
                if asin in found:
                    duplicates += 1
                    continue
                found.add(asin)
                kept = {k: v for k, v in record.items() if k not in DROPPED_KEYS}
                out.write((json.dumps(kept, ensure_ascii=False) + "\n").encode("utf-8"))
        os.replace(tmp, out_path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {
        "lines_read": total,
        "in_scope": len(scope),
        "found": len(found),
        "not_found": len(scope) - len(found),
        "duplicates": duplicates,
    }


def m1_output_dir(config: RunConfig) -> Path:
    return config.path("outputs") / "m1" / f"v{config.module('M1')['version']}"


def extract_dir(config: RunConfig) -> Path:
    """Extracted metadata depends on M1's scope, so the folder name carries the M1 version."""
    return config.path("outputs") / "m2" / f"extract_m1v{config.module('M1')['version']}"


def load_scope(m1_dir: Path, category: str) -> Set[str]:
    """Item ids of one category from a finished M1 output."""
    if not (m1_dir / "m1.done").is_file():
        raise RuntimeError(f"{m1_dir} has no m1.done; run M1 first")
    doc = read_json(m1_dir / "items_in_scope.json")
    if doc["item_key"] != ITEM_KEY:
        raise ValueError(f"M2 needs M1 item_key={ITEM_KEY!r}, got {doc['item_key']!r}")
    return {item["asin"] for item in doc["items"] if item["category"] == category}


def run_extract(config: RunConfig, category: str) -> Dict[str, Any]:
    """Extract one category, or return the saved counts if it is already done."""
    files = config.module("M2")["metadata_files"]
    if category not in files:
        raise ValueError(f"unknown category {category!r}, expected one of {sorted(files)}")

    out_path = extract_dir(config) / f"{category}.jsonl.gz"
    stats_path = extract_dir(config) / f"{category}.stats.json"
    if out_path.is_file() and stats_path.is_file():
        print(f"[M2] {category} already extracted, skipping", file=sys.stderr)
        return read_json(stats_path)

    scope = load_scope(m1_output_dir(config), category)
    stats = extract_category(config.path("raw") / RAW_SUBDIR / files[category], scope, out_path)
    write_json(stats_path, stats)
    return stats


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Extract in-scope Amazon metadata for M2")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--category", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(run_extract(load_config(args.config), args.category), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

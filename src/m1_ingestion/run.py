"""M1 entry point (design.md §3 flow, §4 versioning, architecture.md §8 interface).

    python -m src.m1_ingestion.run --config /app/run_config.json

Output goes to {outputs}/m1/v{version}.tmp/, is validated, gets m1.done, and is
then renamed to {outputs}/m1/v{version}/. A finished version is never overwritten.
"""
import argparse
import json
import shutil
import sys
from array import array
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Set

import numpy as np

from src.common.config import ModuleInputs, ModuleOutputs, RunConfig, get_git_commit, load_config
from src.common.io_utils import ensure_dir, iter_jsonl, write_json
from src.m1_ingestion.filter import FilterStats, k_core, passes_basic_filter
from src.m1_ingestion.loader import Review, hash64, item_id, normalize
from src.m1_ingestion.phase0 import compute_overlap
from src.m1_ingestion.split import sample_users, split_users
from src.m1_ingestion.validate import ValidationReport, validate_outputs
from src.m1_ingestion.writer import build_items_in_scope, build_split_metadata, build_user_records

MODULE_ID = "M1"
RAW_SUBDIR = "amazon_reviews_2023"
OUTPUT_FILES = ["users_train.json", "users_val.json", "users_test.json",
                "items_in_scope.json", "split_metadata.json", "m1.done"]


class M1ValidationError(RuntimeError):
    def __init__(self, report: ValidationReport):
        super().__init__(f"M1 validation failed: {report.failed()}")
        self.report = report


def _log(msg: str) -> None:
    print(f"[M1] {msg}", file=sys.stderr, flush=True)


def _clean_reviews(path: Path, category: str, stats: Dict[str, int] = None):
    """Yield reviews that pass the basic filter. Counts into `stats` if given."""
    counter = FilterStats()
    unidentifiable = 0
    for raw in iter_jsonl(path):
        review = normalize(raw, category)
        if review is None:
            unidentifiable += 1
            continue
        reason = passes_basic_filter(review)
        counter.record(reason)
        if reason is None:
            yield review
    if stats is not None:
        stats.update(counter.to_dict(), dropped_unidentifiable=unidentifiable)


def _users_to_keep(
    sampled: Dict[str, List[int]], kept_users: Dict[str, List[int]], linked: bool
) -> Dict[str, Set[int]]:
    """Which users' reviews to keep in each category (design.md §3.3).

    linked=True  -> every selected user, in every category where they passed k-core,
                    even if they were sampled from a different category.
    linked=False -> only the users sampled from that category.
    """
    if not linked:
        return {cat: set(users) for cat, users in sampled.items()}
    selected = {u for users in sampled.values() for u in users}
    return {cat: {u for u in users if u in selected} for cat, users in kept_users.items()}


def run(config: RunConfig, inputs: ModuleInputs = ModuleInputs()) -> ModuleOutputs:
    p = config.module(MODULE_ID)
    k, item_key, categories = p["k_core"], p["item_key"], p["categories"]
    final_dir = config.path("outputs") / "m1" / f"v{p['version']}"
    tmp_dir = final_dir.with_name(final_dir.name + ".tmp")
    outputs = ModuleOutputs(MODULE_ID, final_dir, OUTPUT_FILES)

    if (final_dir / "m1.done").is_file():
        _log(f"{final_dir} already done, skipping")
        return outputs
    if final_dir.exists():
        raise RuntimeError(f"{final_dir} exists without m1.done; inspect and remove it by hand")
    if tmp_dir.exists():
        _log(f"removing unfinished {tmp_dir}")
        shutil.rmtree(tmp_dir)

    # Pass 1: filter + k-core per category, keeping only 64-bit hashes in memory
    filter_stats, kcore_stats, kept_users, kept_items = {}, {}, {}, {}
    for cat in sorted(categories):
        users, items = array("Q"), array("Q")
        filter_stats[cat] = {}
        for r in _clean_reviews(config.path("raw") / RAW_SUBDIR / categories[cat], cat, filter_stats[cat]):
            users.append(hash64(r.user_id))
            items.append(hash64(item_id(r, item_key)))
        result = k_core(np.frombuffer(users, dtype=np.uint64), np.frombuffer(items, dtype=np.uint64), k)
        kcore_stats[cat] = result.stats()
        kept_users[cat] = result.kept_users.tolist()
        kept_items[cat] = set(result.kept_items.tolist())
        _log(f"{cat}: {filter_stats[cat]} -> k-core {kcore_stats[cat]}")

    phase0 = compute_overlap(kept_users, p["overlap_link_threshold"])
    sampled = sample_users(kept_users, p["max_users_per_category"], config.seed)
    split_by_hash = {}
    for split, hashes in split_users(
        {h for hs in sampled.values() for h in hs}, p["split_ratio"], config.seed
    ).items():
        split_by_hash.update(dict.fromkeys(hashes, split))
    _log(f"phase0 overlap_rate={phase0['overlap_rate']:.4f}, users selected={len(split_by_hash)}")

    keep = _users_to_keep(sampled, kept_users, phase0["cross_category_linked"])
    if phase0["cross_category_linked"]:
        # Counted here, before Pass 2, so validate.py can compare it with the written files
        categories_per_user = Counter(u for users in keep.values() for u in users)
        phase0["selected_multi_category_users"] = sum(n >= 2 for n in categories_per_user.values())
        _log(f"selected users in 2+ categories: {phase0['selected_multi_category_users']}")

    # Pass 2: re-read and keep full reviews of selected users, on k-core items only
    reviews: List[Review] = []
    split_of: Dict[str, str] = {}
    for cat in sorted(categories):
        for r in _clean_reviews(config.path("raw") / RAW_SUBDIR / categories[cat], cat):
            uh = hash64(r.user_id)
            if uh in keep[cat] and hash64(item_id(r, item_key)) in kept_items[cat]:
                reviews.append(r)
                split_of[r.user_id] = split_by_hash[uh]

    records = build_user_records(reviews, split_of, phase0["cross_category_linked"], item_key)
    ensure_dir(tmp_dir)
    for split, recs in records.items():
        write_json(tmp_dir / f"users_{split}.json", recs)
    write_json(tmp_dir / "items_in_scope.json", build_items_in_scope(records, item_key))
    write_json(tmp_dir / "split_metadata.json", build_split_metadata(
        records=records, seed=config.seed, split_date=datetime.now(timezone.utc), k_core=k,
        split_ratio=p["split_ratio"], item_key=item_key,
        max_users_per_category=p["max_users_per_category"], git_commit=get_git_commit(),
        config=config.raw, filter_stats=filter_stats, kcore_stats=kcore_stats, phase0=phase0,
    ))

    report = validate_outputs(tmp_dir, p.get("min_train_users", 1000))
    if not report.passed:
        raise M1ValidationError(report)  # tmp_dir is kept for inspection
    write_json(tmp_dir / "m1.done", report.to_dict())
    tmp_dir.rename(final_dir)
    _log(f"done -> {final_dir}")
    return outputs


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run M1: data ingestion & filter")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        run(load_config(args.config))
    except M1ValidationError as e:
        print(json.dumps(e.report.to_dict(), ensure_ascii=False, indent=2))
        _log(str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

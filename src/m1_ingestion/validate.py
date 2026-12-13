"""M1 completion checklist (requirement "เกณฑ์ความสมบูรณ์", design.md §5).

Usage:  python -m src.m1_ingestion.validate <output_dir> [--min-train-users N]
Exit code 0 = every check passed, 1 = at least one failed.
"""
import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List

from src.common.io_utils import read_json
from src.m1_ingestion.split import SPLITS

REQUIRED_FILES = (
    "users_train.json", "users_val.json", "users_test.json",
    "items_in_scope.json", "split_metadata.json",
)
MIN_VERIFIED_RATIO = 0.95  # must be strictly greater
# Not exactly 1.0: an item listed in two categories is kept once, so a user can lose a category
MIN_CROSS_CATEGORY_KEPT = 0.99


@dataclass
class ValidationReport:
    checks: List[Dict[str, Any]] = field(default_factory=list)

    def add(self, name: str, passed: bool, detail: Any) -> None:
        self.checks.append({"name": name, "passed": bool(passed), "detail": detail})

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(c["passed"] for c in self.checks)

    def failed(self) -> List[str]:
        return [c["name"] for c in self.checks if not c["passed"]]

    def to_dict(self) -> Dict[str, Any]:
        return {"passed": self.passed, "checks": self.checks}


def _is_iso_datetime(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


def validate_outputs(output_dir: Path, min_train_users: int = 1000) -> ValidationReport:
    report = ValidationReport()
    output_dir = Path(output_dir)

    missing = [f for f in REQUIRED_FILES if not (output_dir / f).is_file()]
    report.add("files_present", not missing, {"missing": missing})
    if missing:
        return report

    users = {s: read_json(output_dir / f"users_{s}.json") for s in SPLITS}
    items_doc = read_json(output_dir / "items_in_scope.json")
    meta = read_json(output_dir / "split_metadata.json")

    # 1. No user_id in more than one split
    ids = {s: {r["user_id"] for r in users[s]} for s in SPLITS}
    overlaps = {f"{a}&{b}": len(ids[a] & ids[b]) for a, b in combinations(SPLITS, 2)}
    report.add("splits_disjoint", not any(overlaps.values()), overlaps)

    # 2. At least min_train_users train users in every category that was processed
    categories = sorted(meta.get("filter_stats", {}))
    train_users: Dict[str, set] = {c: set() for c in categories}
    for record in users["train"]:
        for p in record["purchases"]:
            train_users.setdefault(p["category"], set()).add(record["user_id"])
    train_counts = {c: len(u) for c, u in sorted(train_users.items())}
    report.add(
        "min_train_users_per_category",
        bool(train_counts) and all(n >= min_train_users for n in train_counts.values()),
        {"min": min_train_users, "counts": train_counts},
    )

    # 3. verified_purchase ratio > 95% over every purchase in every split
    purchases = [p for s in SPLITS for r in users[s] for p in r["purchases"]]
    verified = sum(1 for p in purchases if p.get("verified_purchase") is True)
    ratio = verified / len(purchases) if purchases else 0.0
    report.add("verified_ratio", ratio > MIN_VERIFIED_RATIO,
               {"ratio": ratio, "verified": verified, "total": len(purchases)})

    # 4. split_metadata records seed and date
    seed = meta.get("seed")
    seed_ok = isinstance(seed, int) and not isinstance(seed, bool)
    date_ok = _is_iso_datetime(meta.get("split_date"))
    report.add("metadata_seed_and_date", seed_ok and date_ok,
               {"seed": seed, "split_date": meta.get("split_date")})

    # 5. Phase 0 result recorded (whatever the value)
    phase0 = meta.get("phase0") or {}
    rate = phase0.get("overlap_rate")
    phase0_ok = (isinstance(rate, (int, float)) and not isinstance(rate, bool)
                 and isinstance(phase0.get("cross_category_linked"), bool))
    report.add("phase0_recorded", phase0_ok, {"overlap_rate": rate,
               "cross_category_linked": phase0.get("cross_category_linked")})

    # Extra (design.md §3.3): when linked, selected users keep their history from every category
    if phase0.get("cross_category_linked") is True:
        expected = phase0.get("selected_multi_category_users")
        actual = sum(
            len({p["category"] for p in r["purchases"]}) >= 2 for s in SPLITS for r in users[s]
        )
        recorded = isinstance(expected, int) and not isinstance(expected, bool)
        report.add("cross_category_history_kept",
                   recorded and actual >= expected * MIN_CROSS_CATEGORY_KEPT,
                   {"expected_users": expected, "actual_users": actual})

    # Extra (design.md §5): every purchased item is in items_in_scope
    item_key = items_doc.get("item_key", "parent_asin")
    in_scope = {i["asin"] for i in items_doc.get("items", [])}
    not_in_scope = sorted({p.get(item_key) for p in purchases} - in_scope)
    report.add("items_cover_purchases", not not_in_scope,
               {"missing_count": len(not_in_scope), "examples": not_in_scope[:5]})

    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate M1 outputs")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--min-train-users", type=int, default=1000)
    args = parser.parse_args(argv)

    report = validate_outputs(args.output_dir, args.min_train_users)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())

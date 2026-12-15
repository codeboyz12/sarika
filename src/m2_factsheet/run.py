"""M2 entry point (design.md §4, architecture.md §8).

    python -m src.m2_factsheet.extract --config /app/run_config.json --category <each category>
    python -m src.m2_factsheet.run --config /app/run_config.json

Output goes to {outputs}/m2/v{version}.tmp/, is validated, gets m2.done, and is then
renamed to {outputs}/m2/v{version}/. A finished version is never overwritten.
"""
import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, Set

from src.common.config import ModuleInputs, ModuleOutputs, RunConfig, get_git_commit, load_config
from src.common.io_utils import ensure_dir, iter_jsonl, read_json, write_json
from src.m2_factsheet.abo import abo_fields, iter_listings, match_abo
from src.m2_factsheet.amazon import amazon_fields
from src.m2_factsheet.extract import extract_dir, m1_output_dir
from src.m2_factsheet.report import build_completeness_report, build_index, match_stats
from src.m2_factsheet.sheet import build_sheet, exclusion_reason, item_title, merge_fields
from src.m2_factsheet.validate import load_scope, validate_outputs

MODULE_ID = "M2"
ABO_CATEGORY = "Home_and_Kitchen"   # requirement §3: ABO enriches Home & Kitchen only
ABO_FILE = Path("abo") / "abo-listings.tar"
OUTPUT_FILES = ["fact_sheets", "fact_sheet_index.json", "completeness_report.json", "m2.done"]


class M2ValidationError(RuntimeError):
    def __init__(self, report):
        super().__init__(f"M2 validation failed: {report.failed()}")
        self.report = report


def _log(msg: str) -> None:
    print(f"[M2] {msg}", file=sys.stderr, flush=True)


def _children(m1_dir: Path, category: str) -> Dict[str, Set[str]]:
    """parent_asin -> asins bought in M1 (all splits). Only ids are read, no user data is kept."""
    children: Dict[str, Set[str]] = {}
    for split in ("train", "val", "test"):
        for user in read_json(m1_dir / f"users_{split}.json"):
            for p in user["purchases"]:
                if p["category"] == category:
                    children.setdefault(p["parent_asin"], set()).add(p["asin"])
    return children


def run(config: RunConfig, inputs: ModuleInputs = ModuleInputs()) -> ModuleOutputs:
    p = config.module(MODULE_ID)
    final_dir = config.path("outputs") / "m2" / f"v{p['version']}"
    tmp_dir = final_dir.with_name(final_dir.name + ".tmp")
    outputs = ModuleOutputs(MODULE_ID, final_dir, OUTPUT_FILES)
    if (final_dir / "m2.done").is_file():
        _log(f"{final_dir} already done, skipping")
        return outputs
    if final_dir.exists():
        raise RuntimeError(f"{final_dir} exists without m2.done; inspect and remove it by hand")

    m1_dir = inputs.upstream.get("M1", m1_output_dir(config))
    if not (m1_dir / "m1.done").is_file():
        raise RuntimeError(f"{m1_dir} has no m1.done; run M1 first")
    scope = load_scope(m1_dir)
    extract_stats = {}
    for category in sorted(p["metadata_files"]):
        stats_path = extract_dir(config) / f"{category}.stats.json"
        if not stats_path.is_file():
            raise RuntimeError(f"{category} is not extracted yet; run: python -m src.m2_factsheet.extract "
                               f"--config <run_config.json> --category {category}")
        extract_stats[category] = read_json(stats_path)
    if tmp_dir.exists():
        _log(f"removing unfinished {tmp_dir}")
        shutil.rmtree(tmp_dir)

    sheets, excluded, conflicts = [], [], Counter()
    matched = enriched = 0
    for category in sorted(p["metadata_files"]):
        mine = {asin for asin, cat in scope.items() if cat == category}
        records = {r["parent_asin"]: r for r in iter_jsonl(extract_dir(config) / f"{category}.jsonl.gz")}
        abo = {}
        if category == ABO_CATEGORY:
            abo = match_abo(mine, _children(m1_dir, category), iter_listings(config.path("raw") / ABO_FILE))
            matched = len(abo)
        for asin in sorted(mine):
            record = records.get(asin)
            fields = amazon_fields(record, p["currency"]) if record else []
            if asin in abo:
                fields, clashes = merge_fields(fields, abo_fields(*abo[asin]))
                conflicts.update(clashes)
                enriched += any(f.source == "abo" for f in fields)
            reason = exclusion_reason(record, fields, p["min_fields"])
            if reason:
                excluded.append({"asin": asin, "category": category, "reason": reason, "field_count": len(fields)})
                continue
            sheet = build_sheet(asin, item_title(record), category, fields)
            write_json(tmp_dir / "fact_sheets" / f"{asin}.json", sheet)
            sheets.append(sheet)
        _log(f"{category}: {len(mine)} in scope, {sum(s['category'] == category for s in sheets)} sheets")

    ensure_dir(tmp_dir / "fact_sheets")
    write_json(tmp_dir / "fact_sheet_index.json", build_index(sheets))
    write_json(tmp_dir / "completeness_report.json", build_completeness_report(
        sheets=sheets, excluded=excluded, scope_by_category=Counter(scope.values()),
        abo=match_stats(sum(c == ABO_CATEGORY for c in scope.values()), matched, enriched),
        conflicts=conflicts, extract_stats=extract_stats, min_fields=p["min_fields"],
        m1_version=config.module("M1")["version"], git_commit=get_git_commit(), config=config.raw))

    report = validate_outputs(tmp_dir, scope, p["min_fields"])
    if not report.passed:
        raise M2ValidationError(report)  # tmp_dir is kept for inspection
    write_json(tmp_dir / "m2.done", report.to_dict())
    tmp_dir.rename(final_dir)
    _log(f"done -> {final_dir}")
    return outputs


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run M2: fact sheet builder")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        run(load_config(args.config))
    except M2ValidationError as e:
        print(json.dumps(e.report.to_dict(), ensure_ascii=False, indent=2))
        _log(str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""M2 completion checklist (requirement "เกณฑ์ความสมบูรณ์", design.md §6).

Usage:  python -m src.m2_factsheet.validate <output_dir> --m1-dir <m1_output_dir> [--min-fields N]
Exit code 0 = every check passed, 1 = at least one failed.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.common.io_utils import read_json
from src.m1_ingestion.validate import ValidationReport
from src.m2_factsheet.sheet import field_id

REQUIRED = ("fact_sheets", "fact_sheet_index.json", "completeness_report.json")
FIELD_KEYS = {"name", "value", "source"}
EXAMPLES = 5  # how many problem asins to show per check


def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError(f"duplicate keys in {[k for k, _ in pairs]}")
    return dict(pairs)


def _read_sheet(path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """(sheet, None) or (None, error). Plain json.load would hide a repeated field_id key."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f, object_pairs_hook=_no_duplicate_keys), None
    except ValueError as e:
        return None, str(e)


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _field_ok(field: Any) -> bool:
    """Keys are name, value, source (+ unit) and every value is a non-empty string."""
    return (isinstance(field, dict) and FIELD_KEYS <= set(field) <= FIELD_KEYS | {"unit"}
            and all(_nonempty(v) for v in field.values()))


def _price_ok(index_says: bool, sheet: Dict[str, Any]) -> bool:
    prices = [f.get("value") for f in sheet["fields"].values() if f.get("name") == "price"]
    if index_says != bool(prices):
        return False
    try:
        return all(float(p) > 0 for p in prices)
    except (TypeError, ValueError):
        return False


def _check(report: ValidationReport, name: str, problems: Dict[str, str], **detail: Any) -> None:
    examples = dict(sorted(problems.items())[:EXAMPLES])
    report.add(name, not problems, {"count": len(problems), "examples": examples, **detail})


def validate_outputs(output_dir: Path, scope: Dict[str, str], min_fields: int = 5) -> ValidationReport:
    """scope: parent_asin -> category, from M1's items_in_scope.json."""
    report = ValidationReport()
    output_dir = Path(output_dir)
    missing = [name for name in REQUIRED if not (output_dir / name).exists()]
    report.add("files_present", not missing, {"missing": missing})
    if missing:
        return report

    index = read_json(output_dir / "fact_sheet_index.json")["items"]
    completeness = read_json(output_dir / "completeness_report.json")
    excluded = completeness.get("excluded", [])
    entry = {item["asin"]: item for item in index}
    files = {p.stem: p for p in (output_dir / "fact_sheets").glob("*.json")}

    # 1. Every in-scope asin has a fact sheet or a reason
    listed = Counter([i["asin"] for i in index] + [e["asin"] for e in excluded])
    accounted = {a: "listed more than once (index and/or excluded)" for a, n in listed.items() if n > 1}
    accounted.update({a: "neither in index nor excluded" for a in set(scope) - set(listed)})
    accounted.update({a: "not in M1 scope" for a in set(listed) - set(scope)})
    accounted.update({a: "index and fact_sheets/ do not match" for a in set(entry) ^ set(files)})
    accounted.update({e["asin"]: "excluded without a reason"
                      for e in excluded if not _nonempty(e.get("reason"))})

    read = {asin: _read_sheet(path) for asin, path in sorted(files.items())}
    sheets = {asin: sheet for asin, (sheet, _) in read.items() if sheet is not None}
    unreadable = {asin: error for asin, (_, error) in read.items() if error is not None}
    for asin, sheet in sheets.items():
        if sheet.get("asin") != asin or sheet.get("category") != scope.get(asin):
            accounted.setdefault(asin, "asin or category in the file does not match")
    _check(report, "every_asin_accounted", accounted,
           in_scope=len(scope), with_sheet=len(entry), excluded=len(excluded))

    # 2. field_id unique (no repeated JSON key), sequential, and names unique
    ids: Dict[str, str] = dict(unreadable)
    for asin, sheet in sheets.items():
        fields = sheet.get("fields") or {}
        names = [f.get("name") for f in fields.values() if isinstance(f, dict)]
        if list(fields) != [field_id(i) for i in range(1, len(fields) + 1)]:
            ids[asin] = "field ids are not field_01, field_02, ... in order"
        elif len(set(names)) != len(names):
            ids[asin] = "field name used twice"
    _check(report, "field_ids_unique", ids)

    # 3. Match rates recorded
    abo, icecat = completeness.get("abo") or {}, completeness.get("icecat") or {}
    abo_ok = abo.get("status") == "used" and all(
        isinstance(abo.get(k), (int, float)) and not isinstance(abo.get(k), bool)
        for k in ("total", "matched", "rate"))
    icecat_ok = icecat.get("status") == "excluded" and _nonempty(icecat.get("reason"))
    report.add("match_rates_recorded", abo_ok and icecat_ok, {"abo": abo, "icecat": icecat})

    # 4. At least min_fields, and the index count matches the file
    few = {asin: f"{len(s.get('fields') or {})} fields" for asin, s in sheets.items()
           if len(s.get("fields") or {}) < min_fields
           or (asin in entry and entry[asin]["field_count"] != len(s.get("fields") or {}))}
    _check(report, "min_fields", few, min=min_fields)

    # 5. No empty or null values
    empty = {asin: "empty or null value" for asin, s in sheets.items()
             if not all(_nonempty(s.get(k)) for k in ("asin", "title", "category"))
             or not all(_field_ok(f) for f in (s.get("fields") or {}).values())}
    _check(report, "no_empty_values", empty)

    # Extra (design.md §6): has_price matches the file, and the price is positive
    price = {asin: "has_price does not match, or price is not positive" for asin, s in sheets.items()
             if asin in entry and not _price_ok(entry[asin]["has_price"], s)}
    _check(report, "has_price_consistent", price)
    return report


def load_scope(m1_dir: Path) -> Dict[str, str]:
    return {i["asin"]: i["category"] for i in read_json(Path(m1_dir) / "items_in_scope.json")["items"]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate M2 outputs")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--m1-dir", type=Path, required=True)
    parser.add_argument("--min-fields", type=int, default=5)
    args = parser.parse_args(argv)
    report = validate_outputs(args.output_dir, load_scope(args.m1_dir), args.min_fields)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())

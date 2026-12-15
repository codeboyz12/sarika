"""Build fact_sheet_index.json and completeness_report.json (design.md §5). Pure functions."""
import statistics
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional

ICECAT = {"status": "excluded", "reason": "license"}  # design.md D4


def has_price(sheet: Dict[str, Any]) -> bool:
    return any(f["name"] == "price" for f in sheet["fields"].values())


def build_index(sheets: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One entry per fact sheet, sorted by asin."""
    items = [
        {"asin": s["asin"], "category": s["category"],
         "field_count": len(s["fields"]), "has_price": has_price(s)}
        for s in sorted(sheets, key=lambda s: s["asin"])
    ]
    return {"items": items}


def _rate(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def match_stats(total: int, matched: int, enriched: int) -> Dict[str, Any]:
    """matched = items with an ABO listing; enriched = items that got at least one field from it.

    Both are reported because many matched listings have no usable English value,
    so the match rate alone would overstate what ABO adds.
    """
    return {"status": "used", "total": total, "matched": matched, "rate": _rate(matched, total),
            "enriched": enriched, "enriched_rate": _rate(enriched, total)}


def _field_count_stats(counts: List[int]) -> Optional[Dict[str, float]]:
    if not counts:
        return None
    return {"min": min(counts), "median": statistics.median(counts), "max": max(counts)}


def build_completeness_report(
    *,
    sheets: List[Dict[str, Any]],
    excluded: List[Dict[str, Any]],
    scope_by_category: Mapping[str, int],
    abo: Dict[str, Any],
    conflicts: Mapping[str, int],
    extract_stats: Mapping[str, Any],
    min_fields: int,
    m1_version: int,
    git_commit: str,
    config: Mapping[str, Any],
) -> Dict[str, Any]:
    """excluded: [{"asin", "category", "reason", "field_count"}]; conflicts: field name -> count."""
    per_category: Dict[str, Any] = {}
    for category in sorted(scope_by_category):
        mine = [s for s in sheets if s["category"] == category]
        reasons = Counter(e["reason"] for e in excluded if e["category"] == category)
        priced = sum(has_price(s) for s in mine)
        per_category[category] = {
            "in_scope": scope_by_category[category],
            "passed": len(mine),
            "excluded": dict(sorted(reasons.items())),
            "with_price": priced,
            "price_rate": _rate(priced, len(mine)),
            "field_count": _field_count_stats([len(s["fields"]) for s in mine]),
        }
    return {
        "m1_version": m1_version,
        "git_commit": git_commit,
        "min_fields": min_fields,
        "config": dict(config),
        "totals": {
            "in_scope": sum(scope_by_category.values()),
            "passed": len(sheets),
            "excluded": len(excluded),
            "with_price": sum(has_price(s) for s in sheets),
        },
        "categories": per_category,
        "field_count": _field_count_stats([len(s["fields"]) for s in sheets]),
        "icecat": dict(ICECAT),
        "abo": dict(abo),
        "conflicts": dict(sorted(conflicts.items())),
        "extract": dict(extract_stats),
        "excluded": sorted(excluded, key=lambda e: e["asin"]),
    }

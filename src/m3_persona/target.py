"""Choose each user's target item and build Layer 1 (design.md §4.1–4.2). Pure functions.

Layer 1 is copied from M1 and M2 data only: no inference.
The target is the most recent purchase that has a price in M2, so every review
Layer 2 sees was written before the target purchase.
"""
from typing import Any, Dict, Iterable, List, Mapping, Optional

NO_PRICED_PURCHASE = "no_priced_purchase"  # exclusion reason (design D5)
PRICE_FIELD = "price"


def price_index(index_doc: Mapping[str, Any]) -> Dict[str, bool]:
    """M2 fact_sheet_index.json -> {asin: has_price}."""
    return {item["asin"]: bool(item["has_price"]) for item in index_doc["items"]}


def choose_target(purchases: Iterable[Mapping[str, Any]],
                  prices: Mapping[str, bool]) -> Optional[Mapping[str, Any]]:
    """Latest purchase whose parent_asin has a priced fact sheet, or None.

    Ties on timestamp go to the larger review_id, so the choice never depends on input order.
    """
    priced = [p for p in purchases if prices.get(p["parent_asin"], False)]
    if not priced:
        return None
    return max(priced, key=lambda p: (p["timestamp"], p["review_id"]))


def find_price(sheet: Mapping[str, Any]) -> Optional[Dict[str, str]]:
    """{"field_id", "value"} of the sheet's price field, or None."""
    for field_id, field in sorted(sheet["fields"].items()):
        if field["name"] == PRICE_FIELD:
            return {"field_id": field_id, "value": field["value"]}
    return None


def build_layer1(purchases: List[Mapping[str, Any]], target: Mapping[str, Any],
                 sheet: Mapping[str, Any]) -> Dict[str, Any]:
    """Layer 1 for one user. `sheet` is the M2 fact sheet of the target's parent_asin."""
    if sheet["asin"] != target["parent_asin"]:
        raise ValueError(f"fact sheet {sheet['asin']} is not the target {target['parent_asin']}")
    if sheet["category"] != target["category"]:
        raise ValueError(f"category differs for {sheet['asin']}: "
                         f"M1 {target['category']!r}, M2 {sheet['category']!r}")
    price = find_price(sheet)
    if price is None:
        raise ValueError(f"target {sheet['asin']} has no price field")
    return {
        "target_item": {"asin": sheet["asin"], "category": sheet["category"], "title": sheet["title"]},
        "reference_price": price["value"],
        "price_field_id": price["field_id"],
        "purchase_count": len(purchases),
        "categories_purchased": sorted({p["category"] for p in purchases}),
    }

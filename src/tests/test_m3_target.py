import itertools

import pytest

from src.m3_persona.target import (
    NO_PRICED_PURCHASE, build_layer1, choose_target, find_price, price_index,
)


def purchase(rid, asin, ts, category="Clothing"):
    return {"review_id": rid, "asin": "child-" + asin, "parent_asin": asin, "category": category,
            "rating": 5.0, "title": "t", "text": "x", "timestamp": ts, "verified_purchase": True}


def sheet(asin, category="Clothing", names=("store", "price", "brand")):
    fields = {f"field_{i:02d}": {"name": n, "value": "19.99" if n == "price" else "v",
                                 "source": "amazon_metadata"}
              for i, n in enumerate(names, start=1)}
    return {"asin": asin, "title": f"Title {asin}", "category": category, "fields": fields}


PRICES = {"A": True, "B": True, "C": False}


def test_price_index_reads_m2_index():
    doc = {"items": [{"asin": "A", "category": "Clothing", "field_count": 6, "has_price": True},
                     {"asin": "C", "category": "Clothing", "field_count": 5, "has_price": False}]}
    assert price_index(doc) == {"A": True, "C": False}


def test_latest_priced_purchase_wins_and_unpriced_newer_one_is_skipped():
    purchases = [purchase("r1", "A", 100), purchase("r2", "B", 200), purchase("r3", "C", 300)]
    assert choose_target(purchases, PRICES)["review_id"] == "r2"


def test_item_missing_from_m2_counts_as_unpriced():
    purchases = [purchase("r1", "A", 100), purchase("r2", "Z", 500)]
    assert choose_target(purchases, PRICES)["review_id"] == "r1"


def test_tie_on_timestamp_is_broken_by_review_id_whatever_the_input_order():
    purchases = [purchase("r1", "A", 100), purchase("r9", "B", 100), purchase("r5", "A", 100)]
    chosen = {choose_target(list(order), PRICES)["review_id"]
              for order in itertools.permutations(purchases)}
    assert chosen == {"r9"}


def test_no_priced_purchase_returns_none():
    assert choose_target([purchase("r1", "C", 100)], PRICES) is None
    assert choose_target([], PRICES) is None
    assert NO_PRICED_PURCHASE == "no_priced_purchase"


def test_find_price_returns_field_id_and_value():
    assert find_price(sheet("A")) == {"field_id": "field_02", "value": "19.99"}
    assert find_price(sheet("A", names=("store", "brand"))) is None


def test_layer1_is_copied_from_m1_and_m2():
    purchases = [purchase("r1", "A", 100, "Clothing"), purchase("r2", "B", 200, "Home_and_Kitchen"),
                 purchase("r3", "C", 300, "Clothing")]
    target = choose_target(purchases, PRICES)
    layer1 = build_layer1(purchases, target, sheet("B", "Home_and_Kitchen"))
    assert layer1 == {
        "target_item": {"asin": "B", "category": "Home_and_Kitchen", "title": "Title B"},
        "reference_price": "19.99",
        "price_field_id": "field_02",
        "purchase_count": 3,
        "categories_purchased": ["Clothing", "Home_and_Kitchen"],
    }


@pytest.mark.parametrize("bad_sheet, message", [
    (sheet("A"), "is not the target"),
    (sheet("B", "Electronics"), "category differs"),
    (sheet("B", names=("store", "brand")), "no price field"),
])
def test_layer1_rejects_inconsistent_inputs(bad_sheet, message):
    target = purchase("r2", "B", 200)
    with pytest.raises(ValueError, match=message):
        build_layer1([target], target, bad_sheet)

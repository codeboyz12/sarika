import pytest

from src.m2_factsheet.report import build_completeness_report, build_index, has_price, match_stats


def sheet(asin, category, names):
    return {"asin": asin, "title": "t", "category": category,
            "fields": {f"field_{i:02d}": {"name": n, "value": "1", "source": "amazon_metadata"}
                       for i, n in enumerate(names, start=1)}}


SHEETS = [
    sheet("B2", "Clothing", ["store", "a", "b", "c", "d"]),
    sheet("A1", "Clothing", ["price", "store", "a", "b", "c", "d", "e"]),
    sheet("C3", "Electronics", ["price", "a", "b", "c", "d", "e", "f", "g", "h"]),
]
EXCLUDED = [
    {"asin": "Z9", "category": "Clothing", "reason": "too_few_fields", "field_count": 3},
    {"asin": "Y8", "category": "Clothing", "reason": "no_metadata", "field_count": 0},
    {"asin": "X7", "category": "Electronics", "reason": "no_metadata", "field_count": 0},
]


def report(**overrides):
    args = dict(sheets=SHEETS, excluded=EXCLUDED, scope_by_category={"Clothing": 4, "Electronics": 2},
                abo=match_stats(0, 0, 0), conflicts={"store": 2, "color": 1}, extract_stats={},
                min_fields=5, m1_version=2, git_commit="abc1234", config={"version": 1})
    args.update(overrides)
    return build_completeness_report(**args)


def test_has_price():
    assert has_price(SHEETS[1]) and not has_price(SHEETS[0])


def test_index_is_sorted_and_counts_fields():
    assert build_index(SHEETS) == {"items": [
        {"asin": "A1", "category": "Clothing", "field_count": 7, "has_price": True},
        {"asin": "B2", "category": "Clothing", "field_count": 5, "has_price": False},
        {"asin": "C3", "category": "Electronics", "field_count": 9, "has_price": True},
    ]}


def test_per_category_numbers():
    assert report()["categories"] == {
        "Clothing": {"in_scope": 4, "passed": 2, "excluded": {"no_metadata": 1, "too_few_fields": 1},
                     "with_price": 1, "price_rate": 0.5,
                     "field_count": {"min": 5, "median": 6.0, "max": 7}},
        "Electronics": {"in_scope": 2, "passed": 1, "excluded": {"no_metadata": 1},
                        "with_price": 1, "price_rate": 1.0,
                        "field_count": {"min": 9, "median": 9, "max": 9}},
    }


def test_totals_and_fixed_parts():
    r = report()
    assert r["totals"] == {"in_scope": 6, "passed": 3, "excluded": 3, "with_price": 2}
    assert r["icecat"] == {"status": "excluded", "reason": "license"}
    assert list(r["conflicts"]) == ["color", "store"]
    assert [e["asin"] for e in r["excluded"]] == ["X7", "Y8", "Z9"]
    assert (r["m1_version"], r["git_commit"], r["min_fields"]) == (2, "abc1234", 5)


def test_category_with_no_sheets_does_not_divide_by_zero():
    r = report(scope_by_category={"Clothing": 4, "Electronics": 2, "Home_and_Kitchen": 0})
    assert r["categories"]["Home_and_Kitchen"] == {
        "in_scope": 0, "passed": 0, "excluded": {}, "with_price": 0, "price_rate": 0.0, "field_count": None}


def test_empty_run():
    r = report(sheets=[], excluded=[], scope_by_category={})
    assert r["totals"] == {"in_scope": 0, "passed": 0, "excluded": 0, "with_price": 0}
    assert r["field_count"] is None


@pytest.mark.parametrize("args, expected", [
    ((63452, 247, 121), {"status": "used", "total": 63452, "matched": 247, "rate": 247 / 63452,
                         "enriched": 121, "enriched_rate": 121 / 63452}),
    ((0, 0, 0), {"status": "used", "total": 0, "matched": 0, "rate": 0.0,
                 "enriched": 0, "enriched_rate": 0.0}),
])
def test_match_stats(args, expected):
    assert match_stats(*args) == expected

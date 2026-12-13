import json

import pytest

from src.m2_factsheet.amazon import SOURCE, Field, amazon_fields, parse_price

RECORD = {
    "parent_asin": "B1", "title": "Running Shoes", "main_category": "AMAZON FASHION",
    "price": 99.95, "store": "ASICS", "average_rating": 4.5, "rating_number": 3626,
    "categories": ["Clothing, Shoes & Jewelry", "Women", "Shoes"],
    "details": {"Item Weight": "2 Pounds", "Department": "womens",
                "Best Sellers Rank": {"Shoes": 5}, "Color": "Unknown"},
    "features": ["Rubber sole", "", "Imported", "Rubber sole"],
    "description": ["Light and", "fast."],
}


def _by_name(record):
    return {f.name: f for f in amazon_fields(record, "USD")}


def test_full_record_gives_fields_in_fixed_order():
    assert amazon_fields(RECORD, "USD") == [
        Field("price", "99.95", SOURCE, "USD"),
        Field("store", "ASICS", SOURCE),
        Field("average_rating", "4.5", SOURCE),
        Field("rating_number", "3626", SOURCE),
        Field("category_path", "Clothing, Shoes & Jewelry > Women > Shoes", SOURCE),
        Field("department", "womens", SOURCE),       # details sorted by name
        Field("item_weight", "2", SOURCE, "pounds"),
        Field("feature_01", "Rubber sole", SOURCE),  # empty and repeated bullets are skipped
        Field("feature_02", "Imported", SOURCE),
        Field("description", "Light and fast.", SOURCE),
    ]


@pytest.mark.parametrize("raw, expected", [
    (99.95, "99.95"), (100.0, "100.00"), (7, "7.00"), ("12.99", "12.99"), ("$1,299.00", "1299.00"),
])
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


@pytest.mark.parametrize("raw", [
    None, "", "None", 0, 0.0, -5.0, 0.001, float("nan"), True,
    "from 12.99", "12.99 - 19.99", "—", "free", [9.99],
])
def test_missing_or_unclear_price_gives_no_field(raw):
    assert parse_price(raw) is None
    assert "price" not in _by_name({**RECORD, "price": raw})


def test_details_as_json_string_gives_the_same_result():
    as_string = {**RECORD, "details": json.dumps(RECORD["details"])}
    assert amazon_fields(as_string, "USD") == amazon_fields(RECORD, "USD")


def test_detail_key_order_does_not_matter():
    details = {"Special Features": "B", "Special features": "C", "Special Feature": "A", "Size": "M"}
    forward = amazon_fields({"details": details}, "USD")
    backward = amazon_fields({"details": dict(reversed(details.items()))}, "USD")

    assert forward == backward
    assert [(f.name, f.value) for f in forward] == [("size", "M"), ("special_feature", "A")]


def test_unusable_first_spelling_falls_back_to_the_next():
    fields = _by_name({"details": {"Brand": "Unknown", "Brand Name": "Sony"}})
    assert fields["brand"].value == "Sony"


def test_detail_cannot_replace_or_stand_in_for_a_main_field():
    fields = _by_name({**RECORD, "price": None, "details": {"Price": "5.00", "Store": "Other"}})
    assert "price" not in fields
    assert fields["store"].value == "ASICS"


def test_no_rating_fields_without_ratings():
    fields = _by_name({**RECORD, "average_rating": 5.0, "rating_number": 0})
    assert "average_rating" not in fields and "rating_number" not in fields


@pytest.mark.parametrize("record", [
    {},
    {"price": None, "store": None, "average_rating": None, "rating_number": None,
     "categories": [], "details": {}, "features": [], "description": []},
    {"categories": None, "details": "", "features": None, "description": None},
])
def test_empty_record_gives_no_fields(record):
    assert amazon_fields(record, "USD") == []


def test_to_dict_has_no_unit_key_without_a_unit():
    assert Field("store", "ASICS", SOURCE).to_dict() == {
        "name": "store", "value": "ASICS", "source": "amazon_metadata"}
    assert Field("price", "9.99", SOURCE, "USD").to_dict() == {
        "name": "price", "value": "9.99", "unit": "USD", "source": "amazon_metadata"}

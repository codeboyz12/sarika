import pytest

from src.m2_factsheet.amazon import Field
from src.m2_factsheet.sheet import (NO_METADATA, NO_TITLE, TOO_FEW_FIELDS, build_sheet, exclusion_reason,
                                    field_id, item_title, merge_fields)


def amazon(name, value, unit=None):
    return Field(name, value, "amazon_metadata", unit)


def abo(name, value, unit=None):
    return Field(name, value, "abo", unit)


AMAZON = [amazon("price", "9.99", "USD"), amazon("store", "Acme"), amazon("color", "Black")]


def test_new_extra_fields_go_after_primary():
    merged, conflicts = merge_fields(AMAZON, [abo("material", "Wood")])
    assert merged == AMAZON + [abo("material", "Wood")]
    assert conflicts == []


def test_clash_keeps_primary_and_reports_only_real_disagreement():
    merged, conflicts = merge_fields(AMAZON, [abo("color", "black"), abo("store", "Other")])
    assert merged == AMAZON
    assert conflicts == ["store"]  # "black" vs "Black" is the same value


def test_different_unit_is_a_conflict():
    primary = [amazon("item_weight", "2", "pounds")]
    assert merge_fields(primary, [abo("item_weight", "2", "kilograms")])[1] == ["item_weight"]


def test_adding_a_source_never_changes_amazon_ids():
    without = build_sheet("A", "T", "Home_and_Kitchen", merge_fields(AMAZON, [])[0])["fields"]
    with_extra = build_sheet(
        "A", "T", "Home_and_Kitchen",
        merge_fields(AMAZON, [abo("material", "Wood"), abo("item_weight", "1", "pounds")])[0])["fields"]

    assert {k: with_extra[k] for k in without} == without
    assert with_extra["field_04"]["source"] == "abo"


def test_build_sheet_schema():
    assert build_sheet("B1", "Shoes", "Clothing", AMAZON[:2]) == {
        "asin": "B1", "title": "Shoes", "category": "Clothing",
        "fields": {
            "field_01": {"name": "price", "value": "9.99", "unit": "USD", "source": "amazon_metadata"},
            "field_02": {"name": "store", "value": "Acme", "source": "amazon_metadata"},
        },
    }


def test_ids_are_sequential_and_unique_past_99():
    fields = [amazon(f"feature_{i:03d}", "x") for i in range(1, 121)]
    ids = list(build_sheet("A", "T", "Electronics", fields)["fields"])

    assert ids[:2] == ["field_01", "field_02"] and ids[98:101] == ["field_99", "field_100", "field_101"]
    assert len(set(ids)) == 120
    assert (field_id(1), field_id(10), field_id(100)) == ("field_01", "field_10", "field_100")


def test_duplicate_names_are_rejected():
    with pytest.raises(ValueError, match="duplicate field names"):
        build_sheet("A", "T", "Electronics", [amazon("store", "a"), amazon("store", "b")])


# --- exclusion ---

RECORD = {"parent_asin": "A", "title": "  Lamp "}


def test_item_title():
    assert item_title(RECORD) == "Lamp"
    assert item_title({"title": " "}) is None
    assert item_title(None) is None


@pytest.mark.parametrize("record, n_fields, reason", [
    (None, 9, NO_METADATA),
    ({"parent_asin": "A"}, 9, NO_TITLE),
    ({"parent_asin": "A", "title": "None"}, 9, NO_TITLE),
    (RECORD, 4, TOO_FEW_FIELDS),
    (RECORD, 5, None),       # exactly min_fields passes
    (RECORD, 0, TOO_FEW_FIELDS),
])
def test_exclusion_reason(record, n_fields, reason):
    fields = [amazon(f"f{i}", "x") for i in range(n_fields)]
    assert exclusion_reason(record, fields, min_fields=5) == reason

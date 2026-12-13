import gzip
import io
import json
import tarfile

import pytest

from src.m2_factsheet.abo import SOURCE, abo_fields, english_text, iter_listings
from src.m2_factsheet.amazon import Field


def _text(locale, value):
    return {"language_tag": locale, "value": value}


def _side(value, unit="inches"):
    return {"value": value, "unit": unit, "normalized_value": {"value": value, "unit": unit}}


LISTING = {
    "item_id": "B1",
    "material": [_text("es_US", "Madera"), _text("en_US", "Wood"), _text("en_US", "Metal")],
    "color": [{**_text("en_US", "Chestnut"), "standardized_values": ["Brown"]}],
    "item_dimensions": {"height": _side(5.5), "length": _side(17.0), "width": _side(16)},
    "item_weight": [_side(0.6349313146, "pounds")],
}


def test_all_fields_in_fixed_order():
    assert abo_fields(LISTING, via_child=False) == [
        Field("material", "Wood, Metal", SOURCE),
        Field("color", "Chestnut", SOURCE),  # the listing's own word, not the standardized one
        Field("item_dimensions", "17 x 16 x 5.5 inches", SOURCE),  # length x width x height
        Field("item_weight", "0.6349", SOURCE, "pounds"),
    ]


def test_child_match_leaves_out_variant_facts():
    assert [f.name for f in abo_fields(LISTING, via_child=True)] == ["material", "item_weight"]


def test_listing_without_usable_data():
    assert abo_fields({"item_id": "B1"}, via_child=False) == []


# --- language ---

def test_only_one_english_locale_is_used():
    entries = [_text("en_CA", "Satin"), _text("en_US", "Cotton"), _text("en_GB", "Linen")]
    assert english_text(entries) == "Cotton"


@pytest.mark.parametrize("entries, expected", [
    ([_text("en_IN", "Steel"), _text("en_GB", "Iron")], "Iron"),
    ([_text("en_SG", "Teak"), _text("en_AU", "Oak")], "Oak"),            # unlisted locales: alphabetical
    ([_text("en_US", "  "), _text("en_CA", "Glass")], "Glass"),          # empty US value is not chosen
    ([_text("en_US", "Cotton"), _text("en_US", "Cotton")], "Cotton"),
    ([_text("de_DE", "Baumwolle"), _text("zh_CN", "棉质")], None),
    ([{"value": "no language"}], None),
    ([], None),
    (None, None),
])
def test_english_text(entries, expected):
    assert english_text(entries) == expected


# --- numbers and units ---

@pytest.mark.parametrize("value, unit, expected", [
    (280, "grams", ("280", "grams")),
    (2.0, "kilograms", ("2", "kilograms")),
    (100, "grams", ("100", "grams")),  # zeros before the decimal point stay
])
def test_weight(value, unit, expected):
    field = abo_fields({"item_weight": [_side(value, unit)]}, via_child=False)[0]
    assert (field.value, field.unit) == expected


@pytest.mark.parametrize("weight", [
    _side(0, "pounds"), _side(-1, "pounds"), _side(0.00001, "pounds"), _side("5", "pounds"),
    _side(5, "milligrams"), _side(5, None), {},
])
def test_unusable_weight_is_skipped(weight):
    assert abo_fields({"item_weight": [weight]}, via_child=False) == []


@pytest.mark.parametrize("dimensions", [
    {"height": _side(1), "length": _side(2)},                               # width missing
    {"height": _side(1), "length": _side(2), "width": _side(0)},
    {"height": _side(1), "length": _side(2), "width": _side(3, "feet")},     # mixed units
    {"height": _side(1, "micrometer"), "length": _side(2, "micrometer"), "width": _side(3, "micrometer")},
])
def test_unclear_dimensions_are_skipped(dimensions):
    assert abo_fields({"item_dimensions": dimensions}, via_child=False) == []


# --- reading the tar ---

def _add(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def test_iter_listings_reads_only_metadata_files(tmp_path):
    path = tmp_path / "abo-listings.tar"
    with tarfile.open(path, "w") as tar:
        _add(tar, "listings/README.md", b"not a listing")
        _add(tar, "other/listings_9.json.gz", gzip.compress(b'{"item_id": "NO"}\n'))
        _add(tar, "listings/metadata/listings_0.json.gz",
             gzip.compress(b'{"item_id": "A"}\n\n{"item_id": "B"}\n'))
        _add(tar, "listings/metadata/listings_1.json.gz",
             gzip.compress((json.dumps(LISTING, ensure_ascii=False) + "\n").encode()))

    assert [listing["item_id"] for listing in iter_listings(path)] == ["A", "B", "B1"]

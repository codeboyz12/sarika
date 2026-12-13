import pytest

from src.m2_factsheet.normalize import ALIASES, EXCLUDED_NAMES, UNITS, clean_value, field_name, split_unit


@pytest.mark.parametrize("key, expected", [
    ("Brand", "brand"),
    ("Batteries Required?", "batteries_required"),
    ("Batteries required", "batteries_required"),
    ("Number Of Pieces", "number_of_pieces"),
    ("Indoor/Outdoor Usage", "indoor_outdoor_usage"),
    ("Item Dimensions  LxWxH", "item_dimensions"),  # two spaces, as in the raw data
    ("Item Dimensions LxWxH", "item_dimensions"),
    ("Item Package Dimensions L x W x H", "package_dimensions"),
    ("Package Dimensions", "package_dimensions"),
    ("Age Range (Description)", "age_range"),
    ("Item model number", "model_number"),
    ("Brand Name", "brand"),
])
def test_field_name(key, expected):
    assert field_name(key) == expected


def test_product_and_item_dimensions_stay_separate():
    assert field_name("Product Dimensions") != field_name("Item Dimensions LxWxH")


@pytest.mark.parametrize("key", [
    "Best Sellers Rank", "Is Discontinued By Manufacturer", "Is Discontinued by Manufacturer",
    "Customer Reviews", "ASIN", "", "  ", "???",
])
def test_excluded_or_empty_names(key):
    assert field_name(key) is None


def test_alias_targets_are_final_names():
    for target in ALIASES.values():
        assert target not in ALIASES and target not in EXCLUDED_NAMES
        assert field_name(target) == target


@pytest.mark.parametrize("value, expected", [
    ("  two \n  lines ", "two lines"),
    ("\u200e1.2 pounds\u200f", "1.2 pounds"),
    ("Black &amp; Decker", "Black & Decker"),
    ("ผ้าฝ้าย", "ผ้าฝ้าย"),
    ("No", "No"),          # a real answer, not an empty value
    ("0", "0"),
    (0, "0"),
    (4.5, "4.5"),
    (493, "493"),
])
def test_clean_value_keeps_real_values(value, expected):
    assert clean_value(value) == expected


@pytest.mark.parametrize("value", [
    None, "", "   ", "\u200e", "None", "N/A", "unknown", [], {}, ["x"], {"a": 1}, True, False,
    float("nan"), float("inf"),
])
def test_clean_value_rejects_empty_and_non_text(value):
    assert clean_value(value) is None


@pytest.mark.parametrize("text, expected", [
    ("1.2 pounds", ("1.2", "pounds")),
    ("56.2 Pounds", ("56.2", "pounds")),
    ("7 Inch", ("7", "inches")),
    ("8 GB", ("8", "GB")),
    ("1,500 Square Feet", ("1500", "square feet")),
    (".5 ounces", (".5", "ounces")),
    ("18 Gigabits Per Second", ("18", "gigabits per second")),
    ("3.0 Count", ("3.0", "count")),
])
def test_split_unit(text, expected):
    assert split_unit(text) == expected


@pytest.mark.parametrize("text", [
    "10 x 15 x 6 inches; 2 Pounds",
    "3.3 x 2.5 x 11 inches",
    "USB 3.0",
    "2 in 1",
    "3062A",            # model numbers, not amps or liters
    "3062 A",
    "24mm",             # no space: kept as written
    "100% Cotton",
    "1 TB Portable",
    "2 AA batteries required.",
    "6 years and up",
    "1,50 pounds",      # malformed number
    "12",
    "pounds",
    "",
])
def test_split_unit_leaves_everything_else_unchanged(text):
    assert split_unit(text) == (text, None)


def test_unit_table_is_consistent():
    for spelling, unit in UNITS.items():
        assert spelling == spelling.lower()
        assert UNITS[unit.lower()] == unit  # the written unit is itself an accepted spelling


@pytest.mark.parametrize("value, expected", [
    ("does <b>NOT</b> include", "does NOT include"),
    ("<strong>Brand: </strong>StarTech<br><strong>Model: </strong>FAN6", "Brand: StarTech Model: FAN6"),
    ("<ul><li>One</li><li>Two</li></ul>", "One Two"),
    ("<span style='font-size: 75%'>Note</span>", "Note"),
    ('<a href="http://x.com/?a=1">link</a>', "link"),
    ("<TD align=center>Camp</TD>", "Camp"),
    ("line<br/>break<BR />end", "line break end"),
    ("10<sup>2</sup> units", "10 2 units"),       # must not become "102"
    ("&lt;b&gt;bold&lt;/b&gt;", "bold"),
    ("<p> </p>", None),
])
def test_html_tags_are_removed(value, expected):
    assert clean_value(value) == expected


@pytest.mark.parametrize("text", [
    "<1> A variety of colors <2> NOT include the tablet",
    "Consumption: <3W, Separation: > 45dB",
    "<A New Backlight Experience> This keyboard",
    "<Precise Cutout and Apple Pencil Holder> Fits well",
    "Weight < 5 pounds and > 2 pounds",
])
def test_product_text_in_angle_brackets_is_kept(text):
    assert clean_value(text) == text

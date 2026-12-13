"""Rules that turn raw Amazon detail names and values into fact sheet text (design.md §4.2).

All rules are explicit tables or one regex. Nothing is inferred: when a value does
not clearly match a rule, the original text is kept.
"""
import html
import math
import re
from typing import Any, Optional, Tuple

# Different spellings of the same field, after snake_case
ALIASES = {
    "item_dimensions_lxwxh": "item_dimensions",
    "item_package_dimensions_l_x_w_x_h": "package_dimensions",
    "age_range_description": "age_range",
    "brand_name": "brand",
    "item_model_number": "model_number",
    "special_features": "special_feature",
    "finish_types": "finish_type",
}

# Not product facts, or they change over time
EXCLUDED_NAMES = {
    "best_sellers_rank",
    "is_discontinued_by_manufacturer",
    "customer_reviews",
    "asin",
}

# Text that means "no value"
EMPTY_WORDS = {"none", "null", "nan", "n/a", "not applicable", "unknown"}

# Direction marks and zero-width characters that Amazon puts inside values
INVISIBLE = re.compile("[\u200b\u200e\u200f\ufeff]")

# Real HTML tags only. Sellers also write "<1> Note", "<3W" or "<A New Experience>",
# which is product text, so names must be listed and attributes must look like a="b".
_ATTRIBUTES = r"""(?:\s+[\w-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'<>]+))*\s*/?"""
INLINE_TAG = re.compile(r"</?(?:a|b|i|u|em|strong|span|font|small|big)" + _ATTRIBUTES + ">", re.I)
BLOCK_TAG = re.compile(
    r"</?(?:p|br|hr|div|center|ul|ol|li|h[1-6]|table|tbody|thead|tr|td|th|sup|sub)" + _ATTRIBUTES + ">",
    re.I,
)

# Accepted unit spellings (lower case) -> unit written to the fact sheet.
# Single letters such as "A", "W" or "L" are left out on purpose: they are mostly
# the end of a model number ("3062 A"), not amps, watts or liters.
UNITS = {
    "pound": "pounds", "pounds": "pounds", "lb": "pounds", "lbs": "pounds",
    "ounce": "ounces", "ounces": "ounces", "oz": "ounces",
    "gram": "grams", "grams": "grams",
    "kilogram": "kilograms", "kilograms": "kilograms", "kg": "kilograms",
    "inch": "inches", "inches": "inches", "in": "inches",
    "foot": "feet", "feet": "feet", "ft": "feet",
    "millimeter": "millimeters", "millimeters": "millimeters", "mm": "millimeters",
    "centimeter": "centimeters", "centimeters": "centimeters", "cm": "centimeters",
    "meter": "meters", "meters": "meters",
    "square feet": "square feet",
    "fluid ounce": "fluid ounces", "fluid ounces": "fluid ounces",
    "milliliter": "milliliters", "milliliters": "milliliters", "ml": "milliliters",
    "liter": "liters", "liters": "liters",
    "quart": "quarts", "quarts": "quarts",
    "gallon": "gallons", "gallons": "gallons",
    "cup": "cups", "cups": "cups",
    "volt": "volts", "volts": "volts",
    "watt": "watts", "watts": "watts",
    "amp": "amps", "amps": "amps",
    "mb": "MB", "gb": "GB", "tb": "TB",
    "hz": "Hz", "mhz": "MHz", "ghz": "GHz", "rpm": "RPM", "db": "dB", "mp": "MP",
    "megabits per second": "megabits per second",
    "megabytes per second": "megabytes per second",
    "gigabits per second": "gigabits per second",
    "second": "seconds", "seconds": "seconds",
    "minute": "minutes", "minutes": "minutes",
    "hour": "hours", "hours": "hours",
    "day": "days", "days": "days",
    "degrees": "degrees",
    "degrees celsius": "degrees celsius", "degrees fahrenheit": "degrees fahrenheit",
    "grams per square meter": "grams per square meter",
    "count": "count",
}

# A whole value of the form "<number> <words>", e.g. "1,500 Square Feet"
NUMBER_AND_WORDS = re.compile(r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+) ([A-Za-z][A-Za-z ]*)")


def field_name(key: str) -> Optional[str]:
    """snake_case field name, or None if this detail must not enter the fact sheet."""
    name = re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")
    name = ALIASES.get(name, name)
    return None if not name or name in EXCLUDED_NAMES else name


def clean_value(value: Any) -> Optional[str]:
    """Readable text for a string or number, or None if there is no usable value.

    Lists, dicts and booleans return None: the caller decides how to handle those.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return str(value) if math.isfinite(value) else None
    if not isinstance(value, str):
        return None
    text = INVISIBLE.sub("", html.unescape(value))
    text = BLOCK_TAG.sub(" ", INLINE_TAG.sub("", text))  # block tags separate words, inline tags do not
    text = " ".join(text.split())
    return None if not text or text.lower() in EMPTY_WORDS else text


def split_unit(text: str) -> Tuple[str, Optional[str]]:
    """("1.2 Pounds") -> ("1.2", "pounds"). Anything else -> (text, None), unchanged."""
    match = NUMBER_AND_WORDS.fullmatch(text)
    unit = UNITS.get(match.group(2).lower()) if match else None
    if unit is None:
        return text, None
    return match.group(1).replace(",", ""), unit

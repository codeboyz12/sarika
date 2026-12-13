"""Turn one Amazon metadata record into an ordered list of fields (design.md §4.2).

The order is fixed because field_id is assigned from it later:
    price, store, average_rating, rating_number, category_path
    -> details (sorted by field name) -> feature_01, feature_02, ... -> description
"""
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.m2_factsheet.normalize import clean_value, field_name, split_unit

SOURCE = "amazon_metadata"
SINGLE_PRICE = re.compile(r"\$?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?")
MAIN_NAMES = ("price", "store", "average_rating", "rating_number", "category_path", "description")


@dataclass(frozen=True)
class Field:
    name: str
    value: str
    source: str
    unit: Optional[str] = None

    def to_dict(self) -> Dict[str, str]:
        """JSON form. "unit" is left out when there is none: fact sheets must not contain null."""
        result = {"name": self.name, "value": self.value}
        if self.unit is not None:
            result["unit"] = self.unit
        result["source"] = self.source
        return result


def parse_price(raw: Any) -> Optional[str]:
    """Price with 2 decimals, or None when it is missing or not one clear positive number.

    A range or "from 12.99" returns None: picking one of the numbers would be a guess.
    """
    text = clean_value(raw)
    match = SINGLE_PRICE.fullmatch(text) if text else None
    if match is None:
        return None
    price = f"{float(match.group(1).replace(',', '') + (match.group(2) or '')):.2f}"
    return price if float(price) > 0 else None


def _texts(raw: Any) -> List[str]:
    """Cleaned, non-empty, unique strings from a list (or a single string), in order."""
    values = raw if isinstance(raw, list) else [raw]
    cleaned = (clean_value(v) for v in values)
    return list(dict.fromkeys(t for t in cleaned if t is not None))


def _detail_fields(raw: Any) -> List[Field]:
    """One field per detail, sorted by name.

    If two raw keys map to the same name, the first key in alphabetical order wins,
    so the result does not depend on the key order of the input.
    """
    details = json.loads(raw) if isinstance(raw, str) and raw.strip() else raw
    if not isinstance(details, dict):
        return []
    by_name: Dict[str, Field] = {}
    for key in sorted(details):
        name, text = field_name(key), clean_value(details[key])
        if name is None or text is None or name in MAIN_NAMES or name in by_name:
            continue
        value, unit = split_unit(text)
        by_name[name] = Field(name, value, SOURCE, unit)
    return [by_name[name] for name in sorted(by_name)]


def amazon_fields(record: Dict[str, Any], currency: str) -> List[Field]:
    """All usable fields of one metadata record. Missing values are skipped, never guessed."""
    fields: List[Field] = []

    def add(name: str, value: Optional[str], unit: Optional[str] = None) -> None:
        if value:
            fields.append(Field(name, value, SOURCE, unit))

    add("price", parse_price(record.get("price")), currency)
    add("store", clean_value(record.get("store")))
    rating_number = record.get("rating_number")
    if isinstance(rating_number, int) and rating_number > 0:  # an average over 0 ratings means nothing
        add("average_rating", clean_value(record.get("average_rating")))
        add("rating_number", clean_value(rating_number))
    add("category_path", " > ".join(_texts(record.get("categories"))))

    fields += _detail_fields(record.get("details"))

    for i, text in enumerate(_texts(record.get("features")), start=1):
        add(f"feature_{i:02d}", text)
    add("description", " ".join(_texts(record.get("description"))))
    return fields

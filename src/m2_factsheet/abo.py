"""Read Amazon Berkeley Objects (ABO) listings and turn them into fields (design.md §4.3).

ABO is licensed CC BY 4.0: anything published from it must credit Amazon.com and the
dataset authors. Every field made here carries source="abo" so it can be traced.
"""
import gzip
import json
import tarfile
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Optional, Set, Tuple

from src.m2_factsheet.amazon import Field
from src.m2_factsheet.normalize import UNITS, clean_value

SOURCE = "abo"
LISTINGS_PREFIX = "listings/metadata/"
# Amazon metadata comes from amazon.com, so US English is preferred
ENGLISH_ORDER = ("en_US", "en_CA", "en_GB", "en_IN")
DIMENSIONS = ("length", "width", "height")  # same order as Amazon's "LxWxH"


def iter_listings(tar_path: Path) -> Iterator[Dict[str, Any]]:
    """Yield every listing in abo-listings.tar without unpacking it to disk."""
    with tarfile.open(tar_path) as tar:
        for member in tar:
            if member.name.startswith(LISTINGS_PREFIX) and member.name.endswith(".json.gz"):
                with gzip.open(tar.extractfile(member), "rt", encoding="utf-8") as lines:
                    for line in lines:
                        if line.strip():
                            yield json.loads(line)


def english_text(entries: Any) -> Optional[str]:
    """Text in one English locale, or None if the listing has no English value.

    Only one locale is used: mixing en_US "Cotton" with en_CA "Satin" would describe
    two different listings. Several values in that locale are joined, e.g. "Wood, Metal".
    """
    by_locale: Dict[str, List[str]] = {}
    for entry in entries or []:
        locale, text = entry.get("language_tag") or "", clean_value(entry.get("value"))
        if locale.startswith("en_") and text is not None:
            by_locale.setdefault(locale, []).append(text)
    if not by_locale:
        return None
    others = sorted(set(by_locale) - set(ENGLISH_ORDER))
    best = next(loc for loc in (*ENGLISH_ORDER, *others) if loc in by_locale)
    return ", ".join(dict.fromkeys(by_locale[best]))


def _number(value: Any) -> Optional[str]:
    """Positive number with at most 4 decimals ("17.0" -> "17"), or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if value > 0 and text != "0" else None


def _weight(entries: Any) -> Optional[Field]:
    for entry in entries or []:
        value, unit = _number(entry.get("value")), UNITS.get(entry.get("unit") or "")
        if value and unit:
            return Field("item_weight", value, SOURCE, unit)
    return None


def _dimensions(raw: Any) -> Optional[Field]:
    """"17 x 17 x 5.5 inches" (L x W x H), only if all three sides share one known unit."""
    sides = [(raw or {}).get(name) or {} for name in DIMENSIONS]
    values = [_number(side.get("value")) for side in sides]
    units = {UNITS.get(side.get("unit") or "") for side in sides}
    if None in values or None in units or len(units) != 1:
        return None
    return Field("item_dimensions", f"{' x '.join(values)} {units.pop()}", SOURCE)


def abo_fields(listing: Dict[str, Any], via_child: bool) -> List[Field]:
    """Fields of one listing, in a fixed order.

    via_child=True means the listing is one variant of our item, so facts that differ
    between variants (color, dimensions, weight) are left out: only material is kept.
    """
    fields: List[Optional[Field]] = []
    for name in ("material", "color"):
        text = english_text(listing.get(name))
        fields.append(Field(name, text, SOURCE) if text else None)
    fields.append(_dimensions(listing.get("item_dimensions")))
    fields.append(_weight(listing.get("item_weight")))
    variant_only = ("color", "item_dimensions", "item_weight") if via_child else ()
    return [f for f in fields if f is not None and f.name not in variant_only]


def _preferred(new: Dict[str, Any], current: Optional[Dict[str, Any]]) -> bool:
    """ABO can list one item_id more than once (one per marketplace).

    Keep the amazon.com listing, because our metadata comes from amazon.com;
    otherwise keep the first one read.
    """
    return current is None or (
        new.get("domain_name") == "amazon.com" and current.get("domain_name") != "amazon.com"
    )


def match_abo(
    scope: Set[str], children: Mapping[str, Set[str]], listings: Iterable[Dict[str, Any]]
) -> Dict[str, Tuple[Dict[str, Any], bool]]:
    """parent_asin -> (listing, via_child) for every item that has an ABO listing.

    scope:    parent_asins to match (one category)
    children: parent_asin -> asins that users in M1 actually bought
    A listing of the parent itself is used first. Otherwise the child asins are
    tried in sorted order, so the result does not depend on input order.
    Only listings that could match are kept in memory.
    """
    wanted = set(scope) | {c for parent in scope for c in children.get(parent, ())}
    by_id: Dict[str, Dict[str, Any]] = {}
    for listing in listings:
        item_id = listing.get("item_id")
        if item_id in wanted and _preferred(listing, by_id.get(item_id)):
            by_id[item_id] = listing

    matches: Dict[str, Tuple[Dict[str, Any], bool]] = {}
    for parent in sorted(scope):
        if parent in by_id:
            matches[parent] = (by_id[parent], False)
            continue
        child = next((c for c in sorted(children.get(parent, ())) if c in by_id), None)
        if child is not None:
            matches[parent] = (by_id[child], True)
    return matches

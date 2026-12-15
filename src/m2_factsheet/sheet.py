"""Merge fields, assign field_id and decide whether an item keeps its fact sheet (design.md §4.4).

field_id is given in list order: field_01, field_02, ... Amazon fields come first and
extra sources after them, so adding a source later never moves an Amazon field's id.
"""
from typing import Any, Dict, List, Optional, Tuple

from src.m2_factsheet.amazon import Field
from src.m2_factsheet.normalize import clean_value

NO_METADATA = "no_metadata"
NO_TITLE = "no_title"
TOO_FEW_FIELDS = "too_few_fields"


def _same(a: Field, b: Field) -> bool:
    return (a.value.casefold(), a.unit) == (b.value.casefold(), b.unit)


def merge_fields(primary: List[Field], extra: List[Field]) -> Tuple[List[Field], List[str]]:
    """primary + the extra fields whose name is new.

    On a name clash the primary (Amazon) value is kept. The names where the two
    sources disagree are returned so the report can count them; an equal value
    (ignoring letter case) is not a conflict.
    """
    by_name = {f.name: f for f in primary}
    merged, conflicts = list(primary), []
    for field in extra:
        if field.name not in by_name:
            by_name[field.name] = field
            merged.append(field)
        elif not _same(by_name[field.name], field):
            conflicts.append(field.name)
    return merged, conflicts


def field_id(position: int) -> str:
    """1 -> "field_01". Past 99 it simply grows ("field_100"), so ids stay unique."""
    return f"field_{position:02d}"


def build_sheet(asin: str, title: str, category: str, fields: List[Field]) -> Dict[str, Any]:
    """The fact sheet JSON for one item, in the schema of requirement §"โครงสร้าง fact sheet"."""
    names = [f.name for f in fields]
    if len(set(names)) != len(names):
        raise ValueError(f"{asin}: duplicate field names {sorted({n for n in names if names.count(n) > 1})}")
    return {
        "asin": asin,
        "title": title,
        "category": category,
        "fields": {field_id(i): f.to_dict() for i, f in enumerate(fields, start=1)},
    }


def item_title(record: Optional[Dict[str, Any]]) -> Optional[str]:
    return clean_value(record.get("title")) if record else None


def exclusion_reason(
    record: Optional[Dict[str, Any]], fields: List[Field], min_fields: int
) -> Optional[str]:
    """Why an item gets no fact sheet, or None if it keeps one."""
    if record is None:
        return NO_METADATA
    if item_title(record) is None:
        return NO_TITLE
    if len(fields) < min_fields:
        return TOO_FEW_FIELDS
    return None

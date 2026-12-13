"""Build the content of M1's output files (requirement §6, design.md §4).

Pure functions only — they return dicts/lists; run.py writes them to disk.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from src.m1_ingestion.loader import Review, item_id
from src.m1_ingestion.split import SPLITS

UserRecords = Dict[str, List[Dict[str, Any]]]  # split name -> list of user records


def _purchase(review: Review) -> Dict[str, Any]:
    return {
        "review_id": review.review_id,
        "asin": review.asin,
        "parent_asin": review.parent_asin,
        "category": review.category,
        "rating": review.rating,
        "title": review.title,
        "text": review.text,
        "timestamp": review.timestamp,
        "verified_purchase": review.verified_purchase,
    }


def build_user_records(
    reviews: Iterable[Review], split_of: Mapping[str, str], linked: bool, item_key: str
) -> UserRecords:
    """Group reviews into user records, per split.

    split_of: user_id -> "train" | "val" | "test" (every review's user must be in it).
    linked=True  -> one record per user, purchases from all categories.
    linked=False -> one record per (user, category), with a "category" field.
    A user who reviewed the same item more than once keeps only the earliest review
    (ties broken by review_id so the result is deterministic).
    Records are sorted by (user_id, category); purchases by (timestamp, review_id).
    """
    # (user_id, item) -> earliest review
    earliest: Dict[Tuple[str, str], Review] = {}
    for r in reviews:
        if r.user_id not in split_of:
            raise ValueError(f"user {r.user_id!r} has no split assignment")
        key = (r.user_id, item_id(r, item_key))
        current = earliest.get(key)
        if current is None or (r.timestamp, r.review_id) < (current.timestamp, current.review_id):
            earliest[key] = r

    # group key: user_id (linked) or (user_id, category) (not linked)
    groups: Dict[Tuple[str, str], List[Review]] = {}
    for r in earliest.values():
        group = (r.user_id, "" if linked else r.category)
        groups.setdefault(group, []).append(r)

    result: UserRecords = {name: [] for name in SPLITS}
    for (user_id, category) in sorted(groups):
        purchases = sorted(groups[(user_id, category)], key=lambda r: (r.timestamp, r.review_id))
        record: Dict[str, Any] = {"user_id": user_id}
        if not linked:
            record["category"] = category
        record["purchases"] = [_purchase(r) for r in purchases]
        result[split_of[user_id]].append(record)
    return result


def _purchases(records: Iterable[Dict[str, Any]]):
    for record in records:
        for p in record["purchases"]:
            yield record["user_id"], p


def build_items_in_scope(records: UserRecords, item_key: str) -> Dict[str, Any]:
    """Every item bought by a selected user, from ALL splits (M2 needs test items too)."""
    items = {(p[item_key], p["category"]) for split in SPLITS for _, p in _purchases(records[split])}
    return {
        "item_key": item_key,
        "items": [{"asin": asin, "category": cat} for asin, cat in sorted(items)],
    }


def count_by_split(records: UserRecords, item_key: str) -> Dict[str, Dict[str, Dict[str, int]]]:
    """split -> category -> {users, items, purchases}."""
    counts: Dict[str, Dict[str, Dict[str, int]]] = {}
    for split in SPLITS:
        users: Dict[str, set] = {}
        items: Dict[str, set] = {}
        purchases: Dict[str, int] = {}
        for user_id, p in _purchases(records[split]):
            cat = p["category"]
            users.setdefault(cat, set()).add(user_id)
            items.setdefault(cat, set()).add(p[item_key])
            purchases[cat] = purchases.get(cat, 0) + 1
        counts[split] = {
            cat: {"users": len(users[cat]), "items": len(items[cat]), "purchases": purchases[cat]}
            for cat in sorted(users)
        }
    return counts


def iso_utc(moment: datetime) -> str:
    """Format a timezone-aware datetime as ISO-8601 UTC, e.g. 2026-12-12T10:00:00Z."""
    if moment.tzinfo is None:
        raise ValueError("split_date must be timezone-aware")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_split_metadata(
    *,
    records: UserRecords,
    seed: int,
    split_date: datetime,
    k_core: int,
    split_ratio: Sequence[float],
    item_key: str,
    max_users_per_category: Optional[int],
    git_commit: str,
    config: Mapping[str, Any],
    filter_stats: Mapping[str, Mapping[str, int]],
    kcore_stats: Mapping[str, Mapping[str, int]],
    phase0: Mapping[str, Any],
) -> Dict[str, Any]:
    """Content of split_metadata.json (design.md §4)."""
    return {
        "seed": seed,
        "split_date": iso_utc(split_date),
        "k_core": k_core,
        "split_ratio": list(split_ratio),
        "item_key": item_key,
        "max_users_per_category": max_users_per_category,
        "git_commit": git_commit,
        "config": dict(config),
        "filter_stats": {cat: dict(v) for cat, v in filter_stats.items()},
        "kcore_stats": {cat: dict(v) for cat, v in kcore_stats.items()},
        "phase0": dict(phase0),
        "counts": count_by_split(records, item_key),
        "notes": [
            "k-core is applied on the full graph per category; after user sampling, "
            "items are no longer guaranteed to have >= k reviews."
        ] if max_users_per_category is not None else [],
    }

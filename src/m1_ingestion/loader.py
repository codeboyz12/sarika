"""Turn one raw Amazon Reviews 2023 line into a typed Review (design.md §3.1).

normalize() only reshapes data — it does NOT apply the verified/empty filter
(that is filter.py). It returns None only when a record cannot be identified
at all (missing user_id, asin or timestamp).
"""
import hashlib
from dataclasses import dataclass
from typing import Optional

ITEM_KEYS = ("asin", "parent_asin")


@dataclass(frozen=True)
class Review:
    review_id: str
    user_id: str
    asin: str
    parent_asin: str
    category: str
    rating: Optional[float]
    title: str
    text: str
    timestamp: int  # milliseconds since epoch, as in the raw data
    verified_purchase: bool


def make_review_id(user_id: str, asin: str, timestamp: int) -> str:
    """Stable id for a review, the same across runs (M3 cites it as evidence)."""
    key = f"{user_id}|{asin}|{timestamp}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def hash64(value: str) -> int:
    """Unsigned 64-bit hash of a string, stable across processes (fits numpy uint64).

    Used in Pass 1 to keep user/item ids as compact integers instead of strings.
    """
    return int.from_bytes(hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest(), "big")


def item_id(review: Review, item_key: str) -> str:
    """The item identifier used for k-core and outputs ("parent_asin" per design D1)."""
    if item_key not in ITEM_KEYS:
        raise ValueError(f"item_key must be one of {ITEM_KEYS}, got {item_key!r}")
    return getattr(review, item_key)


def _clean_str(value) -> str:
    return value if isinstance(value, str) else ""


def normalize(raw: dict, category: str) -> Optional[Review]:
    """Build a Review from one raw JSON line, or None if it can't be identified."""
    user_id = _clean_str(raw.get("user_id")).strip()
    asin = _clean_str(raw.get("asin")).strip()
    timestamp = raw.get("timestamp")
    if not user_id or not asin or not isinstance(timestamp, int) or isinstance(timestamp, bool):
        return None

    # Amazon Reviews 2023 always has parent_asin; fall back to asin if a line lacks it,
    # so the item is still counted (as its own product) instead of silently dropped.
    parent_asin = _clean_str(raw.get("parent_asin")).strip() or asin

    rating = raw.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, (int, float)):
        rating = None

    return Review(
        review_id=make_review_id(user_id, asin, timestamp),
        user_id=user_id,
        asin=asin,
        parent_asin=parent_asin,
        category=category,
        rating=float(rating) if rating is not None else None,
        title=_clean_str(raw.get("title")),
        text=_clean_str(raw.get("text")),
        timestamp=timestamp,
        verified_purchase=raw.get("verified_purchase") is True,
    )

"""M1 filters (design.md §3.1–3.2).

This file holds:
- the basic filter (requirement §2): keep only verified purchases with a rating and non-empty text
- k-core (requirement §3): added in T07
"""
from dataclasses import asdict, dataclass
from typing import Dict, Optional

from src.m1_ingestion.loader import Review

DROP_UNVERIFIED = "unverified"
DROP_EMPTY = "empty"


def passes_basic_filter(review: Review) -> Optional[str]:
    """Return the reason to drop the review, or None if it should be kept.

    Checked in this order, so each dropped review is counted under one reason only:
    1. "unverified" — verified_purchase is not True
    2. "empty"      — rating is missing, or text is empty / whitespace only
    """
    if not review.verified_purchase:
        return DROP_UNVERIFIED
    if review.rating is None or not review.text.strip():
        return DROP_EMPTY
    return None


@dataclass
class FilterStats:
    """Counts for one category, saved to split_metadata.filter_stats."""
    total: int = 0
    dropped_unverified: int = 0
    dropped_empty: int = 0
    kept: int = 0

    def record(self, reason: Optional[str]) -> None:
        """Count one review given the result of passes_basic_filter()."""
        self.total += 1
        if reason is None:
            self.kept += 1
        elif reason == DROP_UNVERIFIED:
            self.dropped_unverified += 1
        elif reason == DROP_EMPTY:
            self.dropped_empty += 1
        else:
            raise ValueError(f"unknown drop reason {reason!r}")

    def to_dict(self) -> Dict[str, int]:
        return asdict(self)

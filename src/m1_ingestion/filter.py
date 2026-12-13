"""M1 filters (design.md §3.1–3.2).

This file holds:
- the basic filter (requirement §2): keep only verified purchases with a rating and non-empty text
- k-core (requirement §3): repeatedly drop users and items with fewer than k reviews
"""
from dataclasses import asdict, dataclass
from typing import Dict, Optional

import numpy as np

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


@dataclass
class KCoreResult:
    """Outcome of k_core() for one category. kept_* are sorted unique uint64 hashes."""
    kept_users: np.ndarray
    kept_items: np.ndarray
    iterations: int
    users_before: int
    items_before: int
    edges_before: int  # unique (user, item) pairs, after removing duplicates
    users_after: int
    items_after: int
    edges_after: int

    def stats(self) -> Dict[str, int]:
        """Numbers for split_metadata.kcore_stats (without the large arrays)."""
        return {
            "iterations": self.iterations,
            "users_before": self.users_before, "users_after": self.users_after,
            "items_before": self.items_before, "items_after": self.items_after,
            "edges_before": self.edges_before, "edges_after": self.edges_after,
        }


def k_core(users: np.ndarray, items: np.ndarray, k: int) -> KCoreResult:
    """k-core of the bipartite user-item graph.

    users[j], items[j] = hashed ids of review j (same length, one entry per review).
    The same (user, item) pair appearing several times counts as ONE edge.

    Loop: count each user's and item's degree among the edges still alive, drop
    every edge touching a node with degree < k, repeat until nothing changes.
    `iterations` counts passes including the final one that changed nothing,
    so a graph that is already a k-core gives iterations == 1.
    """
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError(f"k must be a positive integer, got {k!r}")
    users = np.asarray(users, dtype=np.uint64)
    items = np.asarray(items, dtype=np.uint64)
    if users.shape != items.shape or users.ndim != 1:
        raise ValueError("users and items must be 1-D arrays of the same length")

    empty = np.array([], dtype=np.uint64)
    if users.size == 0:
        return KCoreResult(empty, empty, 0, 0, 0, 0, 0, 0, 0)

    # Remove duplicate (user, item) pairs.
    pairs = np.unique(np.stack([users, items], axis=1), axis=0)
    # Map hashes to dense indices 0..n-1 so bincount can count degrees.
    user_ids, user_idx = np.unique(pairs[:, 0], return_inverse=True)
    item_ids, item_idx = np.unique(pairs[:, 1], return_inverse=True)

    alive = np.ones(len(pairs), dtype=bool)
    iterations = 0
    while True:
        iterations += 1
        user_deg = np.bincount(user_idx[alive], minlength=len(user_ids))
        item_deg = np.bincount(item_idx[alive], minlength=len(item_ids))
        next_alive = alive & (user_deg[user_idx] >= k) & (item_deg[item_idx] >= k)
        if next_alive.sum() == alive.sum():
            break
        alive = next_alive

    # After the loop, degrees were computed on the final edge set.
    kept_users = user_ids[user_deg > 0]
    kept_items = item_ids[item_deg > 0]
    return KCoreResult(
        kept_users=kept_users,
        kept_items=kept_items,
        iterations=iterations,
        users_before=len(user_ids),
        items_before=len(item_ids),
        edges_before=len(pairs),
        users_after=len(kept_users),
        items_after=len(kept_items),
        edges_after=int(alive.sum()),
    )

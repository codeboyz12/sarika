"""Phase 0 check: do users appear in more than one category? (requirement §4, design.md §3.3)

overlap_rate = (users present in >= 2 categories) / (all distinct users across categories)

If overlap_rate < threshold (0.05 per requirement), M1 records it and does NOT link
a user's history across categories (one record per (user, category) instead).
"""
from itertools import combinations
from typing import Any, Dict, Hashable, Iterable, Mapping


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def compute_overlap(
    users_by_category: Mapping[str, Iterable[Hashable]], threshold: float
) -> Dict[str, Any]:
    """Compute the Phase 0 metrics that go into split_metadata.phase0.

    users_by_category: category name -> user ids that survived k-core in that category.
    """
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold must be between 0 and 1, got {threshold!r}")

    sets = {cat: set(users) for cat, users in users_by_category.items()}

    # How many categories each user appears in.
    category_count: Dict[Hashable, int] = {}
    for users in sets.values():
        for u in users:
            category_count[u] = category_count.get(u, 0) + 1

    total_users = len(category_count)
    multi = sum(1 for n in category_count.values() if n >= 2)
    overlap_rate = _ratio(multi, total_users)

    pairwise = {}
    for a, b in combinations(sorted(sets), 2):
        inter = len(sets[a] & sets[b])
        union = len(sets[a] | sets[b])
        pairwise[f"{a}|{b}"] = {"intersection": inter, "jaccard": _ratio(inter, union)}

    return {
        "overlap_rate": overlap_rate,
        "threshold": threshold,
        "cross_category_linked": total_users > 0 and overlap_rate >= threshold,
        "total_users": total_users,
        "multi_category_users": multi,
        "users_per_category": {cat: len(sets[cat]) for cat in sorted(sets)},
        "pairwise": pairwise,
    }

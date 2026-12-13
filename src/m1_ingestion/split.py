"""User sampling and train/val/test split (requirement §5, design.md §3.4).

- Inputs are always sorted before any randomness, so the result depends only on
  the SET of users and the seed — never on input order.
- Each random step has its own RNG namespace (src/common/seed.py).
- The split is done once over ALL users (union of categories), so a user who
  appears in several categories still ends up in exactly one split.
"""
import math
from typing import Dict, Hashable, Iterable, List, Mapping, Optional, Sequence

from src.common.seed import make_rng

SPLITS = ("train", "val", "test")


def sample_users(
    users_by_category: Mapping[str, Iterable[Hashable]], max_n: Optional[int], seed: int
) -> Dict[str, List[Hashable]]:
    """Pick at most max_n users per category (None = keep everyone). Returns sorted lists."""
    if max_n is not None and (not isinstance(max_n, int) or isinstance(max_n, bool) or max_n < 1):
        raise ValueError(f"max_n must be a positive integer or None, got {max_n!r}")

    result = {}
    for category in sorted(users_by_category):
        users = sorted(set(users_by_category[category]))
        if max_n is not None and len(users) > max_n:
            rng = make_rng(seed, f"m1.sample.{category}")
            users = sorted(rng.sample(users, max_n))
        result[category] = users
    return result


def _check_ratio(ratio: Sequence[float]) -> None:
    if len(ratio) != 3:
        raise ValueError(f"split ratio must have 3 values (train, val, test), got {list(ratio)}")
    if any(r < 0 for r in ratio):
        raise ValueError(f"split ratio values must be >= 0, got {list(ratio)}")
    if not math.isclose(sum(ratio), 1.0, abs_tol=1e-9):
        raise ValueError(f"split ratio must sum to 1, got {list(ratio)} (sum {sum(ratio)})")


def split_users(
    user_ids: Iterable[Hashable], ratio: Sequence[float], seed: int
) -> Dict[str, List[Hashable]]:
    """Shuffle all users with the seed and cut into train / val / test.

    Sizes: train = floor(n * ratio[0]), val = floor(n * ratio[1]), test = the rest,
    so every user is assigned exactly once. Each list is returned sorted.
    """
    _check_ratio(ratio)
    users = sorted(set(user_ids))
    make_rng(seed, "m1.split").shuffle(users)

    n = len(users)
    n_train = math.floor(n * ratio[0])
    n_val = math.floor(n * ratio[1])
    parts = {
        "train": users[:n_train],
        "val": users[n_train:n_train + n_val],
        "test": users[n_train + n_val:],
    }
    return {name: sorted(parts[name]) for name in SPLITS}

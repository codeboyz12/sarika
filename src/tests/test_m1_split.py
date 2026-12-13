import random

import pytest

from src.m1_ingestion.split import sample_users, split_users

RATIO = [0.70, 0.15, 0.15]
USERS = [f"U{i:04d}" for i in range(1000)]


# --- split_users ---

def test_splits_are_disjoint_and_cover_everyone():
    parts = split_users(USERS, RATIO, seed=42)
    train, val, test = (set(parts[s]) for s in ("train", "val", "test"))

    assert not train & val and not train & test and not val & test
    assert train | val | test == set(USERS)


def test_sizes_follow_ratio():
    parts = split_users(USERS, RATIO, seed=42)

    assert abs(len(parts["train"]) - 700) <= 1
    assert abs(len(parts["val"]) - 150) <= 1
    assert abs(len(parts["test"]) - 150) <= 1


def test_same_seed_same_result_regardless_of_input_order():
    shuffled = USERS[:]
    random.Random(7).shuffle(shuffled)

    assert split_users(USERS, RATIO, seed=42) == split_users(shuffled, RATIO, seed=42)
    # duplicates in the input don't change anything either
    assert split_users(USERS + USERS[:10], RATIO, seed=42) == split_users(USERS, RATIO, seed=42)


def test_different_seed_different_result():
    assert split_users(USERS, RATIO, seed=42) != split_users(USERS, RATIO, seed=43)


def test_works_with_uint64_hash_ids():
    ids = [2**64 - 1 - i for i in range(100)]
    parts = split_users(ids, RATIO, seed=42)

    assert sorted(parts["train"] + parts["val"] + parts["test"]) == sorted(ids)


def test_empty_input():
    assert split_users([], RATIO, seed=42) == {"train": [], "val": [], "test": []}


@pytest.mark.parametrize("bad", [[0.7, 0.2, 0.2], [0.7, 0.3], [1.2, -0.1, -0.1]])
def test_invalid_ratio(bad):
    with pytest.raises(ValueError, match="split ratio"):
        split_users(USERS, bad, seed=42)


# --- sample_users ---

def test_sample_caps_each_category_and_is_subset():
    data = {"A": USERS, "B": USERS[:50]}
    result = sample_users(data, max_n=100, seed=42)

    assert len(result["A"]) == 100 and set(result["A"]) <= set(USERS)
    assert result["B"] == sorted(USERS[:50])  # fewer than max_n -> keep all


def test_sample_none_keeps_everyone():
    assert sample_users({"A": USERS}, max_n=None, seed=42) == {"A": sorted(USERS)}


def test_sample_is_deterministic_and_order_independent():
    shuffled = USERS[:]
    random.Random(7).shuffle(shuffled)

    a = sample_users({"A": USERS}, max_n=100, seed=42)
    assert a == sample_users({"A": shuffled}, max_n=100, seed=42)
    assert a != sample_users({"A": USERS}, max_n=100, seed=43)


def test_sample_categories_use_independent_rng():
    # Same users in two categories -> different samples (namespace includes category)
    result = sample_users({"A": USERS, "B": USERS}, max_n=100, seed=42)
    assert result["A"] != result["B"]


@pytest.mark.parametrize("bad", [0, -5, 2.5, True])
def test_sample_invalid_max_n(bad):
    with pytest.raises(ValueError, match="max_n"):
        sample_users({"A": USERS}, max_n=bad, seed=42)

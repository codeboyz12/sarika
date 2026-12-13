from dataclasses import replace

import numpy as np
import pytest

from src.m1_ingestion.filter import (
    DROP_EMPTY,
    DROP_UNVERIFIED,
    FilterStats,
    k_core,
    passes_basic_filter,
)
from src.m1_ingestion.loader import Review

GOOD = Review(
    review_id="r1", user_id="U1", asin="A1", parent_asin="P1", category="Electronics",
    rating=5.0, title="t", text="Works well.", timestamp=1, verified_purchase=True,
)


# --- basic filter (requirement §2) ---

def test_good_review_is_kept():
    assert passes_basic_filter(GOOD) is None


def test_unverified_is_dropped():
    assert passes_basic_filter(replace(GOOD, verified_purchase=False)) == DROP_UNVERIFIED


def test_missing_rating_is_empty():
    assert passes_basic_filter(replace(GOOD, rating=None)) == DROP_EMPTY


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
def test_blank_text_is_empty(text):
    assert passes_basic_filter(replace(GOOD, text=text)) == DROP_EMPTY


def test_empty_title_alone_is_kept():
    # Requirement only says rating or text; title may be empty.
    assert passes_basic_filter(replace(GOOD, title="")) is None


def test_unverified_and_empty_counts_as_unverified():
    # One reason per review: unverified is checked first.
    assert passes_basic_filter(replace(GOOD, verified_purchase=False, text="")) == DROP_UNVERIFIED


def test_stats_on_mixed_batch():
    reviews = (
        [GOOD] * 4
        + [replace(GOOD, verified_purchase=False)] * 3
        + [replace(GOOD, rating=None), replace(GOOD, text=" ")]
        + [replace(GOOD, verified_purchase=False, rating=None)]
    )
    assert len(reviews) == 10

    stats = FilterStats()
    for r in reviews:
        stats.record(passes_basic_filter(r))

    assert stats.to_dict() == {"total": 10, "dropped_unverified": 4, "dropped_empty": 2, "kept": 4}
    assert stats.total == stats.kept + stats.dropped_unverified + stats.dropped_empty


def test_stats_rejects_unknown_reason():
    with pytest.raises(ValueError, match="unknown drop reason"):
        FilterStats().record("spam")


# --- k-core (requirement §3) ---

def _edges(pairs):
    users = np.array([u for u, _ in pairs], dtype=np.uint64)
    items = np.array([i for _, i in pairs], dtype=np.uint64)
    return users, items


def _naive_k_core(pairs, k):
    """Slow, obviously-correct reference: remove low-degree nodes one round at a time."""
    edges = set(pairs)
    while True:
        u_deg, i_deg = {}, {}
        for u, i in edges:
            u_deg[u] = u_deg.get(u, 0) + 1
            i_deg[i] = i_deg.get(i, 0) + 1
        keep = {(u, i) for u, i in edges if u_deg[u] >= k and i_deg[i] >= k}
        if keep == edges:
            return {u for u, _ in edges}, {i for _, i in edges}
        edges = keep


def test_graph_already_k_core_is_unchanged():
    # complete bipartite 3 users x 3 items: every degree is 3
    pairs = [(u, i) for u in (1, 2, 3) for i in (10, 20, 30)]
    result = k_core(*_edges(pairs), k=3)

    assert result.kept_users.tolist() == [1, 2, 3]
    assert result.kept_items.tolist() == [10, 20, 30]
    assert result.iterations == 1
    assert result.edges_before == result.edges_after == 9


def test_cascading_removal_needs_several_iterations():
    # Core: users 1-2 x items 10-20 (k=2). Chain hanging off it:
    # user 3 reviews items 20 and 30; item 30 is only reviewed by users 3 and 4;
    # user 4 reviews only item 30.
    # Round 1 drops user 4 (deg 1) -> item 30 falls to deg 1 -> round 2 drops item 30
    # -> user 3 falls to deg 1 -> round 3 drops user 3.
    pairs = [(1, 10), (1, 20), (2, 10), (2, 20), (3, 20), (3, 30), (4, 30)]
    result = k_core(*_edges(pairs), k=2)

    assert result.kept_users.tolist() == [1, 2]
    assert result.kept_items.tolist() == [10, 20]
    assert result.iterations >= 2
    assert result.stats() == {
        "iterations": result.iterations,
        "users_before": 4, "users_after": 2,
        "items_before": 3, "items_after": 2,
        "edges_before": 7, "edges_after": 4,
    }


def test_duplicate_pairs_count_as_one_edge():
    # user 1 reviewed item 10 five times: degree is 1, not 5
    pairs = [(1, 10)] * 5
    result = k_core(*_edges(pairs), k=2)

    assert result.edges_before == 1
    assert result.kept_users.size == 0 and result.kept_items.size == 0


@pytest.mark.parametrize("seed, k", [(0, 2), (1, 3), (2, 5)])
def test_matches_naive_reference_on_random_graphs(seed, k):
    rng = np.random.default_rng(seed)
    pairs = list(zip(rng.integers(0, 60, 600).tolist(), rng.integers(1000, 1080, 600).tolist()))
    result = k_core(*_edges(pairs), k=k)

    exp_users, exp_items = _naive_k_core(pairs, k)
    assert set(result.kept_users.tolist()) == exp_users
    assert set(result.kept_items.tolist()) == exp_items

    # Property: inside the kept subgraph, every node has degree >= k
    kept_u, kept_i = set(result.kept_users.tolist()), set(result.kept_items.tolist())
    sub = {(u, i) for u, i in pairs if u in kept_u and i in kept_i}
    assert len(sub) == result.edges_after
    for node_set, pos in ((kept_u, 0), (kept_i, 1)):
        for node in node_set:
            assert sum(1 for e in sub if e[pos] == node) >= k


def test_handles_full_uint64_range():
    big = np.uint64(2**64 - 1)
    users = np.array([big, big, 5, 5], dtype=np.uint64)
    items = np.array([7, big, 7, big], dtype=np.uint64)
    result = k_core(users, items, k=2)

    assert result.kept_users.tolist() == [5, 2**64 - 1]
    assert result.kept_items.tolist() == [7, 2**64 - 1]


def test_empty_input():
    result = k_core(np.array([], dtype=np.uint64), np.array([], dtype=np.uint64), k=5)

    assert result.kept_users.size == 0 and result.kept_items.size == 0
    assert result.iterations == 0 and result.edges_before == 0


@pytest.mark.parametrize("k", [0, -1, 2.5, True])
def test_invalid_k(k):
    with pytest.raises(ValueError, match="k must be"):
        k_core(*_edges([(1, 10)]), k=k)


def test_mismatched_lengths():
    with pytest.raises(ValueError, match="same length"):
        k_core(np.array([1, 2], dtype=np.uint64), np.array([1], dtype=np.uint64), k=1)

from datetime import datetime, timedelta, timezone

import pytest

from src.m1_ingestion.loader import Review
from src.m1_ingestion.writer import (
    build_items_in_scope,
    build_split_metadata,
    build_user_records,
    iso_utc,
)


def rv(user, item, cat="Electronics", ts=1, rid=None):
    return Review(
        review_id=rid or f"{user}-{item}-{ts}", user_id=user, asin=f"{item}-v", parent_asin=item,
        category=cat, rating=5.0, title="t", text="x", timestamp=ts, verified_purchase=True,
    )


REVIEWS = [
    rv("U1", "P1", "Electronics", ts=20),
    rv("U1", "P2", "Clothing", ts=10),
    rv("U2", "P3", "Electronics", ts=5),
    rv("U3", "P4", "Home_and_Kitchen", ts=7),
]
SPLIT_OF = {"U1": "train", "U2": "val", "U3": "test"}


def test_linked_one_record_per_user_across_categories():
    out = build_user_records(REVIEWS, SPLIT_OF, linked=True, item_key="parent_asin")

    assert [r["user_id"] for r in out["train"]] == ["U1"]
    u1 = out["train"][0]
    assert "category" not in u1
    # purchases from both categories, sorted by time
    assert [(p["parent_asin"], p["category"]) for p in u1["purchases"]] == [
        ("P2", "Clothing"), ("P1", "Electronics"),
    ]
    assert [r["user_id"] for r in out["val"]] == ["U2"]
    assert [r["user_id"] for r in out["test"]] == ["U3"]


def test_not_linked_one_record_per_user_and_category():
    out = build_user_records(REVIEWS, SPLIT_OF, linked=False, item_key="parent_asin")

    # U1 has two records (sorted by category), both in train
    assert [(r["user_id"], r["category"]) for r in out["train"]] == [
        ("U1", "Clothing"), ("U1", "Electronics"),
    ]
    for record in out["train"]:
        assert all(p["category"] == record["category"] for p in record["purchases"])


def test_purchase_has_all_fields():
    out = build_user_records([REVIEWS[2]], {"U2": "val"}, linked=True, item_key="parent_asin")

    assert out["val"][0]["purchases"][0] == {
        "review_id": "U2-P3-5", "asin": "P3-v", "parent_asin": "P3", "category": "Electronics",
        "rating": 5.0, "title": "t", "text": "x", "timestamp": 5, "verified_purchase": True,
    }


def test_duplicate_user_item_keeps_earliest():
    reviews = [rv("U1", "P1", ts=30), rv("U1", "P1", ts=10), rv("U1", "P1", ts=20)]
    out = build_user_records(reviews, {"U1": "train"}, linked=True, item_key="parent_asin")

    purchases = out["train"][0]["purchases"]
    assert len(purchases) == 1 and purchases[0]["timestamp"] == 10


def test_duplicate_with_same_timestamp_is_deterministic():
    a, b = rv("U1", "P1", ts=10, rid="bbb"), rv("U1", "P1", ts=10, rid="aaa")
    for order in ([a, b], [b, a]):
        out = build_user_records(order, {"U1": "train"}, linked=True, item_key="parent_asin")
        assert out["train"][0]["purchases"][0]["review_id"] == "aaa"


def test_variants_dedupe_by_item_key():
    # Two variants (different asin) of the same parent_asin: one item under parent_asin,
    # two items under asin.
    a = rv("U1", "P1", ts=1)
    b = Review(**{**a.__dict__, "asin": "P1-other", "review_id": "r2", "timestamp": 2})
    by_parent = build_user_records([a, b], {"U1": "train"}, linked=True, item_key="parent_asin")
    by_asin = build_user_records([a, b], {"U1": "train"}, linked=True, item_key="asin")

    assert len(by_parent["train"][0]["purchases"]) == 1
    assert len(by_asin["train"][0]["purchases"]) == 2


def test_user_without_split_raises():
    with pytest.raises(ValueError, match="no split assignment"):
        build_user_records(REVIEWS, {"U1": "train"}, linked=True, item_key="parent_asin")


def test_items_in_scope_covers_all_splits_without_duplicates():
    reviews = REVIEWS + [rv("U2", "P1", "Electronics", ts=9)]  # P1 bought by train and val users
    out = build_user_records(reviews, SPLIT_OF, linked=True, item_key="parent_asin")

    assert build_items_in_scope(out, "parent_asin") == {
        "item_key": "parent_asin",
        "items": [
            {"asin": "P1", "category": "Electronics"},
            {"asin": "P2", "category": "Clothing"},
            {"asin": "P3", "category": "Electronics"},
            {"asin": "P4", "category": "Home_and_Kitchen"},  # from the test split
        ],
    }


def _metadata(**overrides):
    records = build_user_records(REVIEWS, SPLIT_OF, linked=True, item_key="parent_asin")
    args = dict(
        records=records, seed=42, split_date=datetime(2026, 12, 12, 10, 0, 0, tzinfo=timezone.utc),
        k_core=5, split_ratio=(0.7, 0.15, 0.15), item_key="parent_asin",
        max_users_per_category=5000, git_commit="abc1234", config={"seed": 42},
        filter_stats={"Electronics": {"total": 9}}, kcore_stats={"Electronics": {"iterations": 3}},
        phase0={"overlap_rate": 0.1, "cross_category_linked": True},
    )
    args.update(overrides)
    return build_split_metadata(**args)


def test_metadata_has_required_fields_and_counts():
    meta = _metadata()

    assert meta["seed"] == 42
    assert meta["split_date"] == "2026-12-12T10:00:00Z"
    assert meta["k_core"] == 5 and meta["git_commit"] == "abc1234"
    assert meta["split_ratio"] == [0.7, 0.15, 0.15]
    assert meta["phase0"]["cross_category_linked"] is True
    assert meta["counts"] == {
        "train": {
            "Clothing": {"users": 1, "items": 1, "purchases": 1},
            "Electronics": {"users": 1, "items": 1, "purchases": 1},
        },
        "val": {"Electronics": {"users": 1, "items": 1, "purchases": 1}},
        "test": {"Home_and_Kitchen": {"users": 1, "items": 1, "purchases": 1}},
    }
    assert meta["notes"]  # sampling note present when max_users_per_category is set


def test_metadata_no_sampling_note_without_cap():
    assert _metadata(max_users_per_category=None)["notes"] == []


def test_split_date_converted_to_utc_and_naive_rejected():
    bangkok = timezone(timedelta(hours=7))
    assert iso_utc(datetime(2026, 12, 12, 17, 0, tzinfo=bangkok)) == "2026-12-12T10:00:00Z"
    with pytest.raises(ValueError, match="timezone-aware"):
        iso_utc(datetime(2026, 12, 12, 10, 0))

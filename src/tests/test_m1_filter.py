from dataclasses import replace

import pytest

from src.m1_ingestion.filter import DROP_EMPTY, DROP_UNVERIFIED, FilterStats, passes_basic_filter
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

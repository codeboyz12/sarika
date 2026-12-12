import pytest

from src.m1_ingestion.loader import Review, hash64, item_id, make_review_id, normalize

# Shape of one line in Amazon Reviews 2023 (extra fields like images are ignored)
RAW = {
    "rating": 5.0,
    "title": "Great headphones",
    "text": "Battery lasts all day.",
    "images": [],
    "asin": "B07WGF9H1T",
    "parent_asin": "B07WPARENT",
    "user_id": "AE22236AFRRSMQIKGG7TPTB75QEA",
    "timestamp": 1588687728923,
    "helpful_vote": 3,
    "verified_purchase": True,
}


def test_normalize_full_record():
    r = normalize(RAW, "Electronics")

    assert r == Review(
        review_id="1b52dde41613fd9c",
        user_id="AE22236AFRRSMQIKGG7TPTB75QEA",
        asin="B07WGF9H1T",
        parent_asin="B07WPARENT",
        category="Electronics",
        rating=5.0,
        title="Great headphones",
        text="Battery lasts all day.",
        timestamp=1588687728923,
        verified_purchase=True,
    )


def test_review_id_is_pinned_and_depends_on_timestamp():
    # Pinned value cross-checked with: printf 'U|A|T' | shasum -a 1 | cut -c1-16
    rid = make_review_id("AE22236AFRRSMQIKGG7TPTB75QEA", "B07WGF9H1T", 1588687728923)
    assert rid == "1b52dde41613fd9c"
    assert make_review_id("AE22236AFRRSMQIKGG7TPTB75QEA", "B07WGF9H1T", 1588687728924) != rid


def test_hash64_is_pinned_and_fits_uint64():
    h = hash64("AE22236AFRRSMQIKGG7TPTB75QEA")
    assert h == 4785602487945887776
    assert 0 <= h < 2**64
    assert hash64("B07WGF9H1T") != h


@pytest.mark.parametrize("key, expected", [("asin", "B07WGF9H1T"), ("parent_asin", "B07WPARENT")])
def test_item_id_follows_item_key(key, expected):
    assert item_id(normalize(RAW, "Electronics"), key) == expected


def test_item_id_rejects_unknown_key():
    with pytest.raises(ValueError, match="item_key"):
        item_id(normalize(RAW, "Electronics"), "product_id")


@pytest.mark.parametrize("field, bad", [
    ("user_id", None), ("user_id", ""), ("user_id", "  "),
    ("asin", None), ("asin", ""),
    ("timestamp", None), ("timestamp", "1588687728923"), ("timestamp", True),
])
def test_unidentifiable_record_returns_none(field, bad):
    raw = dict(RAW, **{field: bad})
    assert normalize(raw, "Electronics") is None


def test_missing_parent_asin_falls_back_to_asin():
    raw = {k: v for k, v in RAW.items() if k != "parent_asin"}
    assert normalize(raw, "Electronics").parent_asin == "B07WGF9H1T"


def test_does_not_filter_only_normalizes():
    # Filtering is filter.py's job: unverified / empty records still come back.
    raw = dict(RAW, verified_purchase=False, rating=None, text=None, title=None)
    r = normalize(raw, "Electronics")
    assert r.verified_purchase is False
    assert r.rating is None
    assert r.text == "" and r.title == ""


@pytest.mark.parametrize("value, expected", [(True, True), (False, False), ("true", False), (1, False), (None, False)])
def test_verified_purchase_only_true_for_real_boolean(value, expected):
    assert normalize(dict(RAW, verified_purchase=value), "Electronics").verified_purchase is expected


@pytest.mark.parametrize("value, expected", [(4, 4.0), (3.5, 3.5), ("5", None), (True, None)])
def test_rating_numeric_only(value, expected):
    assert normalize(dict(RAW, rating=value), "Electronics").rating == expected

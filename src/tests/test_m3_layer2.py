import json

import pytest

from src.m3_persona.layer2 import (
    FIELD_DEFINITIONS, FIELDS, INTROS, SCHEMA, build_prompt, parse_layer2, select_reviews,
)


def purchase(rid, asin, ts, title="t", text="x"):
    return {"review_id": rid, "asin": asin, "parent_asin": asin, "category": "Clothing",
            "rating": 4.0, "title": title, "text": text, "timestamp": ts, "verified_purchase": True}


TARGET = purchase("rT", "T", 500, "Target title", "SECRET TARGET REVIEW")
PURCHASES = [purchase("r1", "A", 100, "Old", "a" * 30), purchase("r2", "B", 300, "Mid", "b" * 30),
             TARGET, purchase("r3", "C", 400, "New", "Too heavy to carry, but &#34;perfect for travel&#34;")]


def test_target_review_and_same_item_are_never_selected():
    same_item = purchase("rX", "T", 50, "again", "another review of the target item")
    reviews, truncated = select_reviews(PURCHASES + [same_item], TARGET, 10_000)
    assert [r["review_id"] for r in reviews] == ["r3", "r2", "r1"]  # newest first
    assert not truncated


def test_long_history_drops_whole_older_reviews():
    reviews, truncated = select_reviews(PURCHASES, TARGET, 90)
    assert [r["review_id"] for r in reviews] == ["r3", "r2"] and truncated
    assert reviews[0]["text"].endswith('"perfect for travel"')  # entities decoded


def test_br_tags_become_line_breaks_and_other_angle_text_stays():
    raw = purchase("rB", "B", 400, "Good<BR>value", "Pros:<br /><br />light &amp; small<br/>Cons: <sigh> none")
    shown, _ = select_reviews([raw], TARGET, 10_000)
    assert shown[0]["title"] == "Good\nvalue"
    assert shown[0]["text"] == "Pros:\n\nlight & small\nCons: <sigh> none"
    layer2, stats = parse_layer2(answer(dislikes=field("none", "low", ("rB", "light & small Cons:"))), shown)
    assert stats["quotes_invalid"] == 0  # a quote across a former <br> still matches


def test_newest_review_is_kept_even_if_alone_too_long():
    reviews, truncated = select_reviews(PURCHASES, TARGET, 5)
    assert [r["review_id"] for r in reviews] == ["r3"] and truncated


def test_prompt_has_every_selected_review_and_never_the_target():
    reviews, _ = select_reviews(PURCHASES, TARGET, 10_000)
    system, user, params = build_prompt(reviews, {"C": "Travel Bag"})
    assert all(f"[review_id: {r}]" in user for r in ("r1", "r2", "r3"))
    assert "SECRET TARGET REVIEW" not in user + system and "rT" not in user
    assert "product: Travel Bag" in user and "product: unknown" in user
    assert all(FIELD_DEFINITIONS[f] in system for f in FIELDS)
    assert params["schema"] is SCHEMA and set(SCHEMA["required"]) == set(FIELDS)


def test_prompt_variants_differ_only_in_the_intro():
    reviews, _ = select_reviews(PURCHASES, TARGET, 10_000)
    s0, u0, p0 = build_prompt(reviews, {}, variant=0)
    s1, u1, p1 = build_prompt(reviews, {}, variant=1)
    assert u0 == u1 and p0 == p1
    assert s0.replace(INTROS[0], "") == s1.replace(INTROS[1], "")


REVIEWS, _ = select_reviews(PURCHASES, TARGET, 10_000)


def answer(**fields):
    base = {f: {"value": None, "confidence": "low", "evidence": []} for f in FIELDS}
    base.update(fields)
    return json.dumps(base)


def field(value, confidence, *evidence):
    return {"value": value, "confidence": confidence,
            "evidence": [{"review_id": r, "quote": q} for r, q in evidence]}


def test_valid_evidence_is_kept_and_whitespace_or_case_differences_pass():
    text = answer(dislikes=field("heavy items", "medium", ("r3", "too  HEAVY to carry")))
    layer2, stats = parse_layer2(text, REVIEWS)
    assert layer2["dislikes"] == field("heavy items", "medium", ("r3", "too  HEAVY to carry"))
    assert stats == {"quotes_total": 1, "quotes_invalid": 0, "fields_null": 3,
                     "fields_nulled_no_evidence": 0}


def test_fake_quote_or_unknown_review_is_dropped_and_empty_field_becomes_null_low():
    text = answer(
        preferred_features=field("travel", "high", ("r3", "perfect for travel"), ("r3", "made up words"),
                                 ("rT", "SECRET TARGET REVIEW")),
        dislikes=field("bulky", "high", ("r9", "too heavy")))
    layer2, stats = parse_layer2(text, REVIEWS)
    assert layer2["preferred_features"] == field("travel", "high", ("r3", "perfect for travel"))
    assert layer2["dislikes"] == {"value": None, "confidence": "low", "evidence": []}
    assert stats["quotes_invalid"] == 3 and stats["fields_nulled_no_evidence"] == 1
    assert stats["fields_null"] == 3


def test_null_value_always_means_low_and_no_evidence():
    text = answer(typical_use_case=field(None, "high", ("r3", "perfect for travel")))
    layer2, _ = parse_layer2(text, REVIEWS)
    assert layer2["typical_use_case"] == {"value": None, "confidence": "low", "evidence": []}


def test_duplicate_quotes_are_kept_once():
    text = answer(preferred_features=field("travel", "medium", ("r3", "perfect for travel"),
                                           ("r3", "Perfect for  travel")))
    layer2, _ = parse_layer2(text, REVIEWS)
    assert len(layer2["preferred_features"]["evidence"]) == 1


@pytest.mark.parametrize("bad", [
    "not json",
    json.dumps({"dislikes": {}}),
    answer(dislikes={"value": "x", "confidence": "sure", "evidence": []}),
    answer(dislikes={"value": "x", "confidence": "low", "evidence": "r3"}),
])
def test_broken_output_raises(bad):
    with pytest.raises(ValueError):
        parse_layer2(bad, REVIEWS)

"""Tests for src/annotation/export.py (annotator task A05). Agreement values are worked out by hand."""
from src.annotation import export
from src.m3_persona.layer2 import FIELDS

TEXT = "Light and easy to pack. Battery lasts all day."
REVIEWS = {u: [{"review_id": f"{u}a", "title": "Great bag", "text": TEXT},
               {"review_id": f"{u}b", "title": "Ok", "text": TEXT}] for u in ("U1", "U2", "R1")}


def item(index, user, repeat_of=None):
    return {"index": index, "user_id": user, "repeat_of": repeat_of, "target_review_id": f"{user}T",
            "target_asin": "A1", "stratum": "s", "review_ids_shown": [f"{user}a", f"{user}b"]}


ITEMS = [item(0, "U1"), item(1, "U2"), item(2, "U1", repeat_of="U1")]
MANIFEST = {"codebook_version": "v1", "items": ITEMS, "reserve": [item(-1, "R1")]}


def ev(rid, quote="easy to pack", part="text"):
    start = REVIEWS[rid[:2]][0][part].find(quote) if part == "title" else TEXT.find(quote)
    return {"review_id": rid, "part": part, "quote": quote, "start": start, "end": start + len(quote)}


def value(*evidence, v="light"):
    return {"value": v, "confidence": "medium", "evidence": list(evidence)}


NULL = {"value": None, "confidence": "low", "evidence": []}


def done(user, **fields):
    base = {f: value(ev(f"{user}a")) for f in FIELDS}
    return {"status": "done", "codebook_version": "v1", "seconds_spent": 100, "fields": {**base, **fields}}


def all_done():
    return {0: done("U1"), 1: done("U2"), 2: done("U1")}


def test_complete_passes_and_reports_missing_or_too_few():
    assert export.check_complete(ITEMS, all_done(), 2) == []
    answers = all_done()
    del answers[2]
    answers[1] = {"status": "skipped", "skip_reason": ""}
    problems = export.check_complete(ITEMS, answers, 2)
    assert problems == ["item 1: skip reason", "item 2: not started", "only 1 gold users done, need 2"]


def test_repeat_of_a_skipped_user_is_not_needed():
    answers = {0: {"status": "skipped", "skip_reason": "not English"}, 1: done("U2")}
    assert export.check_complete(ITEMS, answers, 1) == []


def test_null_consistency():
    assert export.check_nulls(ITEMS, all_done()) == []
    answers = all_done()
    answers[0]["fields"]["dislikes"] = {"value": None, "confidence": "high", "evidence": []}
    answers[1]["fields"]["dislikes"] = {"value": None, "confidence": "low", "evidence": [ev("U2a")]}
    answers[2]["fields"]["dislikes"] = value()  # value without evidence
    assert len(export.check_nulls(ITEMS, answers)) == 3


def test_evidence_must_match_text_and_come_from_reviews_shown():
    good = all_done()
    good[1]["fields"]["dislikes"] = value(ev("U2a", "Great", part="title"))
    assert export.check_evidence(ITEMS, good, REVIEWS) == []
    bad = all_done()
    moved = ev("U1a")
    moved["start"] += 1
    bad[0]["fields"]["dislikes"] = value(moved)
    bad[1]["fields"]["dislikes"] = value(ev("U1a"))  # review of another user
    assert len(export.check_evidence(ITEMS, bad, REVIEWS)) == 2


def test_target_review_shown_is_reported():
    items = [dict(ITEMS[0], review_ids_shown=["U1a", "U1T"])]
    assert export.check_evidence(items, {}, REVIEWS) == ["item 0: target review was shown"]


def test_codebook_mismatch_is_reported():
    answers = all_done()
    answers[1]["codebook_version"] = "v0"
    assert export.run_checks(MANIFEST, ITEMS, answers, REVIEWS)["codebook"] == ["item 1: codebook v0"]


def test_agreement_matches_hand_calculation():
    # first:  pf {a,b}   dislikes null   use {a}   quality null
    # repeat: pf {a}     dislikes {b}    use {a}   quality null
    # null agree: pf yes, dislikes no, use yes, quality yes -> 3/4
    # F1 where both have a value: pf 2*1/(2+1) = 0.6667, use 1.0 -> mean 0.8333
    first = done("U1", preferred_features=value(ev("U1a"), ev("U1b")), dislikes=NULL,
                 typical_use_case=value(ev("U1a")), quality_priority=NULL)
    again = done("U1", preferred_features=value(ev("U1a")), dislikes=value(ev("U1b")),
                 typical_use_case=value(ev("U1a")), quality_priority=NULL)
    result = export.agreement(ITEMS, {0: first, 1: done("U2"), 2: again})
    assert result["pairs"] == 1 and result["null_agreement"] == 0.75 and result["review_f1"] == 0.8333
    assert result["per_pair"][0]["fields"]["preferred_features"]["review_f1"] == 0.6667


def test_f1_edge_cases():
    assert export.f1(set(), set()) == 1.0 and export.f1({"a"}, set()) == 0.0


def test_summary_and_gold_records_skip_repeats():
    answers = all_done()
    answers[1]["fields"]["dislikes"] = NULL
    answers[1]["seconds_spent"] = 300
    s = export.summary(ITEMS, answers)
    assert s["done"] == 2 and s["seconds_total"] == 500 and s["seconds_median_per_item"] == 100
    assert s["null_rate"]["dislikes"] == 0.5 and s["null_rate"]["preferred_features"] == 0.0
    records = export.gold_records(ITEMS, answers)
    assert [r["user_id"] for r in records] == ["U1", "U2"]
    assert records[0]["layer2"]["dislikes"]["evidence"] == [{"review_id": "U1a", "quote": "easy to pack"}]

"""Tests for src/annotation/store.py (annotator task A02)."""
import json

import pytest

from src.annotation import store
from src.m3_persona.layer2 import FIELDS


def item(index, user, repeat_of=None, stratum="Electronics|short"):
    return {"index": index, "user_id": user, "repeat_of": repeat_of, "target_asin": "A" + user,
            "stratum": stratum, "review_ids_shown": ["r1"]}


def filled(value="light", evidence=True):
    ev = [{"review_id": "r1", "quote": "so light", "start": 0, "end": 8}] if evidence else []
    return {"value": value, "confidence": "medium", "evidence": ev}


def done_answer():
    return {"status": "done", "skip_reason": None, "seconds_spent": 10,
            "fields": {f: filled() for f in FIELDS}}


def events(tmp_path):
    return [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]


def test_resave_keeps_latest_and_logs_every_save(tmp_path):
    it = item(0, "U1")
    store.save(tmp_path, it, {"status": "in_progress", "fields": {}}, saved_at="t1")
    store.save(tmp_path, it, done_answer(), saved_at="t2")
    got = store.load(tmp_path, it)
    assert got["status"] == "done" and got["saved_at"] == "t2" and got["target_asin"] == "AU1"
    assert [e["saved_at"] for e in events(tmp_path)] == ["t1", "t2"]


def test_failed_write_keeps_old_answer(tmp_path):
    it = item(0, "U1")
    store.save(tmp_path, it, done_answer(), saved_at="t1")
    bad = done_answer()
    bad["seconds_spent"] = object()  # not JSON-serializable: the write fails half-way
    with pytest.raises(TypeError):
        store.save(tmp_path, it, bad)
    assert store.load(tmp_path, it)["saved_at"] == "t1"
    assert len(events(tmp_path)) == 1
    assert not list((tmp_path / "annotations").glob("*.tmp"))


def test_bad_status_rejected(tmp_path):
    with pytest.raises(ValueError):
        store.save(tmp_path, item(0, "U1"), {"status": "finished"})


def test_repeat_goes_to_its_own_file(tmp_path):
    first, again = item(3, "U1"), item(40, "U1", repeat_of="U1")
    store.save(tmp_path, first, done_answer())
    assert store.load(tmp_path, again) is None
    store.save(tmp_path, again, {"status": "in_progress", "fields": {}})
    assert store.answer_path(tmp_path, again).name == "U1.repeat.json"
    assert store.load(tmp_path, first)["status"] == "done"


def test_is_complete_names_missing_fields():
    assert store.is_complete(done_answer()) == (True, [])
    assert store.is_complete(None) == (False, ["not started"])
    a = done_answer()
    a["fields"]["dislikes"] = filled(evidence=False)
    del a["fields"]["quality_priority"]
    ok, missing = store.is_complete(a)
    assert not ok and missing == ["dislikes: no evidence", "quality_priority: not answered"]


def test_null_field_needs_low_confidence_and_no_evidence():
    a = done_answer()
    a["fields"]["dislikes"] = {"value": None, "confidence": "low", "evidence": []}
    assert store.is_complete(a) == (True, [])
    a["fields"]["dislikes"]["confidence"] = "high"
    assert not store.is_complete(a)[0]


def test_all_fields_filled_but_not_marked_done():
    a = done_answer()
    a["status"] = "in_progress"
    assert store.is_complete(a) == (False, ["not marked done"])


def test_skip_needs_reason():
    assert store.is_complete({"status": "skipped", "skip_reason": " "}) == (False, ["skip reason"])
    assert store.is_complete({"status": "skipped", "skip_reason": "no text"}) == (True, [])


def manifest():
    items = [item(0, "U1"), item(1, "U2", stratum="Clothing|long"), item(2, "U1", repeat_of="U1")]
    reserve = [item(-1, "R1"), item(-1, "R2", stratum="Clothing|long")]
    return {"items": items, "reserve": reserve}


def test_skipped_gold_gets_reserve_from_same_stratum():
    answers = {1: {"status": "skipped", "skip_reason": "spam"}}
    items = store.active_items(manifest(), answers)
    assert [i["user_id"] for i in items] == ["U1", "U2", "U1", "R2"]
    assert items[3]["index"] == 3 and items[3]["replaces"] == "U2"


def test_next_incomplete_resumes_and_skips_orphan_repeat():
    m = manifest()
    answers = {}
    assert store.next_incomplete(store.active_items(m, answers), answers) == 0
    answers = {0: {"status": "skipped", "skip_reason": "spam"}, 1: done_answer()}
    items = store.active_items(m, answers)
    assert [i["user_id"] for i in items] == ["U1", "U2", "U1", "R1"]
    assert store.next_incomplete(items, answers) == 3  # repeat of skipped U1 is not needed
    answers[3] = done_answer()
    assert store.next_incomplete(items, answers) is None


def test_load_all_reads_saved_answers(tmp_path):
    items = manifest()["items"]
    store.save(tmp_path, items[0], done_answer())
    store.save(tmp_path, items[2], {"status": "in_progress", "fields": {}})
    got = store.load_all(tmp_path, items)
    assert sorted(got) == [0, 2] and got[2]["repeat_of"] == "U1"

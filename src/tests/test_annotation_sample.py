import json
import random

import pytest

from src.annotation.sample import (
    add_strata, build_manifest, candidates, gold_order, main, pilot_sample,
)
from src.m3_persona.layer2 import CODEBOOK_VERSION

CATS = ("Clothing", "Electronics", "Home_and_Kitchen")


def purchase(rid, asin, ts, cat, text):
    return {"review_id": rid, "asin": asin, "parent_asin": asin, "category": cat, "rating": 5.0,
            "title": "t", "text": text, "timestamp": ts, "verified_purchase": True}


def make_users(n=270):
    """n users; user i has a priced target (latest) and 2 older reviews of varying length."""
    users, prices = [], {}
    for i in range(n):
        cat, uid = CATS[i % 3], f"U{i:04d}"
        prices[f"T{i}"] = True
        users.append({"user_id": uid, "purchases": [
            purchase(f"{uid}-a", f"A{i}", 1, cat, "x" * (10 + i)),
            purchase(f"{uid}-b", f"B{i}", 2, cat, "y" * (5 + i % 7)),
            purchase(f"{uid}-t", f"T{i}", 3, cat, "TARGET REVIEW")]})
    users.append({"user_id": "Z-unpriced", "purchases": [purchase("z", "NOPRICE", 1, "Clothing", "x")]})
    return users, prices


USERS, PRICES = make_users()
CANDS = add_strata(candidates(USERS, PRICES, max_chars=12_000))
PILOT = pilot_sample(CANDS, seed=42, n=100)
GOLD, REPEATS, RESERVE = gold_order(PILOT, seed=42, n_gold=40, n_repeat=4, repeat_after=20)


def test_candidates_hide_the_target_and_skip_users_without_price():
    assert "Z-unpriced" not in {c["user_id"] for c in CANDS} and len(CANDS) == 270
    c = next(c for c in CANDS if c["user_id"] == "U0005")
    assert c["target_review_id"] == "U0005-t" and "U0005-t" not in c["review_ids_shown"]
    assert c["review_ids_shown"] == ["U0005-b", "U0005-a"]  # newest first, same as M3


def test_pilot_covers_all_nine_strata_equally():
    counts = {}
    for c in PILOT:
        counts[c["stratum"]] = counts.get(c["stratum"], 0) + 1
    assert len(counts) == 9 and sorted(counts.values()) == [11] * 8 + [12]


def test_same_seed_same_sample_whatever_the_input_order():
    shuffled = USERS[:]
    random.Random(7).shuffle(shuffled)
    again = pilot_sample(add_strata(candidates(shuffled, PRICES, 12_000)), seed=42, n=100)
    assert [c["user_id"] for c in again] == [c["user_id"] for c in PILOT]
    other = pilot_sample(CANDS, seed=43, n=100)
    assert [c["user_id"] for c in other] != [c["user_id"] for c in PILOT]


def test_gold_is_inside_pilot_and_repeats_come_late():
    pilot_ids = {c["user_id"] for c in PILOT}
    gold_ids = [c["user_id"] for c in GOLD]
    assert len(gold_ids) == len(set(gold_ids)) == 40 and set(gold_ids) <= pilot_ids
    assert {c["user_id"] for c in REPEATS} <= set(gold_ids[:20]) and len(REPEATS) == 4
    assert {c["user_id"] for c in RESERVE} == pilot_ids - set(gold_ids)


def test_manifest_lists_gold_then_repeats_with_enough_gap():
    ann = {"set_id": "gold_v1", "annotator": "A1", "m1_version": 2, "m2_version": 1}
    m = build_manifest(ann, 42, 12_000, "abc1234", GOLD, REPEATS, RESERVE)
    items = m["items"]
    assert [i["index"] for i in items] == list(range(44)) and m["split"] == "train"
    first_seen = {i["user_id"]: i["index"] for i in items if i["repeat_of"] is None}
    for item in items[40:]:
        assert item["repeat_of"] == item["user_id"]
        assert item["index"] - first_seen[item["user_id"]] > 15
    assert all(i["target_review_id"] not in i["review_ids_shown"] for i in items)
    assert m["codebook_version"] == CODEBOOK_VERSION and len(m["reserve"]) == 60


def test_cli_writes_manifest_from_train_only_and_never_overwrites(tmp_path, capsys):
    out = tmp_path / "outputs"
    (out / "m1" / "v2").mkdir(parents=True)
    (out / "m2" / "v1").mkdir(parents=True)
    (out / "m1" / "v2" / "users_train.json").write_text(json.dumps(USERS))
    (out / "m1" / "v2" / "users_test.json").write_text(json.dumps([{"user_id": "TEST-ONLY", "purchases": []}]))
    index = {"items": [{"asin": a, "category": "x", "field_count": 5, "has_price": True} for a in PRICES]}
    (out / "m2" / "v1" / "fact_sheet_index.json").write_text(json.dumps(index))
    config = {"run_id": "t", "seed": 42, "data_paths": {"raw": "r", "outputs": str(out), "cache": "c"},
              "modules": {"M1": {"version": 2}, "M3": {"max_review_chars": 12_000},
                          "ANNOTATION": {"set_id": "gold_v1", "n_pilot": 100, "n_gold": 40, "n_repeat": 4,
                                         "repeat_after": 20, "annotator": "A1", "codebook_version": CODEBOOK_VERSION,
                                         "m1_version": 2, "m2_version": 1}}}
    cfg = tmp_path / "run_config.json"
    cfg.write_text(json.dumps(config))
    assert main(["--config", str(cfg)]) == 0
    path = out / "annotation" / "gold_v1" / "manifest.json"
    manifest = json.loads(path.read_text())
    assert len(manifest["items"]) == 44
    assert "TEST-ONLY" not in path.read_text()
    path.write_text("{}")
    assert main(["--config", str(cfg)]) == 0 and path.read_text() == "{}"
    assert "not overwriting" in capsys.readouterr().err


def test_codebook_mismatch_is_refused(tmp_path):
    cfg = tmp_path / "run_config.json"
    cfg.write_text(json.dumps({"run_id": "t", "seed": 42, "data_paths": {"raw": "r", "outputs": str(tmp_path),
                                                                          "cache": "c"},
                               "modules": {"M3": {"max_review_chars": 1},
                                           "ANNOTATION": {"set_id": "s", "codebook_version": "v9"}}}))
    with pytest.raises(ValueError, match="codebook"):
        main(["--config", str(cfg)])


def test_new_draw_leaves_out_read_users_and_keeps_the_pilot():
    seen = [c["user_id"] for c in GOLD[:4]]
    gold, repeats, reserve = gold_order(PILOT, seed=42, n_gold=40, n_repeat=4, repeat_after=20,
                                        draw=2, exclude=seen)
    ids = {c["user_id"] for c in gold} | {c["user_id"] for c in reserve}
    assert not ids & set(seen) and ids == {c["user_id"] for c in PILOT} - set(seen)
    assert len(gold) == 40 and len(reserve) == 56 and {c["user_id"] for c in repeats} <= ids
    assert [c["user_id"] for c in gold] != [c["user_id"] for c in GOLD]
    # draw 1 with no exclusions is the original sample
    assert gold_order(PILOT, 42, 40, 4, 20, draw=1)[0] == GOLD

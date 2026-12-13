"""End-to-end test of M1 on small synthetic .jsonl.gz files."""
import gzip
import json

import pytest

from src.common.config import parse_config
from src.common.io_utils import read_json
from src.m1_ingestion.run import M1ValidationError, main, run

FILES = {"Electronics": "E.jsonl.gz", "Clothing": "C.jsonl.gz", "Home_and_Kitchen": "H.jsonl.gz"}
SPLIT_FILES = ["users_train.json", "users_val.json", "users_test.json"]


def _line(user, item, ts, verified=True, text="good"):
    return {"user_id": user, "asin": item, "parent_asin": item, "rating": 5.0, "title": "",
            "text": text, "timestamp": ts, "verified_purchase": verified}


def _write_raw(raw_dir):
    """Per category: 10 users x 6 items, all reviewed (degree 6 >= k=5), plus noise."""
    d = raw_dir / "amazon_reviews_2023"
    d.mkdir(parents=True)
    for c, (cat, name) in enumerate(FILES.items()):
        lines = [_line(f"{cat[0]}U{u}", f"{cat[0]}I{i}", ts=c * 1000 + u * 10 + i)
                 for u in range(10) for i in range(6)]
        lines.append(_line(f"{cat[0]}U0", f"{cat[0]}I0", ts=1, verified=False, text="UNVERIFIED"))
        lines.append(_line(f"{cat[0]}LONELY", f"{cat[0]}I0", ts=2))  # degree 1 -> removed by k-core
        lines.append({"asin": "no-user"})                            # unidentifiable
        with gzip.open(d / name, "wt", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(x) for x in lines) + "\n")


def _config(tmp_path, out_name="outputs", **m1_overrides):
    m1 = {"version": 1, "k_core": 5, "split_ratio": [0.7, 0.15, 0.15], "item_key": "parent_asin",
          "max_users_per_category": 8, "overlap_link_threshold": 0.05, "categories": FILES,
          "min_train_users": 1}
    m1.update(m1_overrides)
    return parse_config({
        "run_id": "test", "seed": 42, "modules": {"M1": m1},
        "data_paths": {"raw": str(tmp_path / "raw"), "outputs": str(tmp_path / out_name),
                       "cache": str(tmp_path / "cache")},
    })


@pytest.fixture
def cfg(tmp_path):
    _write_raw(tmp_path / "raw")
    return _config(tmp_path)


def test_end_to_end_produces_all_files(cfg, tmp_path):
    out = run(cfg).output_dir

    assert out == tmp_path / "outputs" / "m1" / "v1"
    assert sorted(p.name for p in out.iterdir()) == sorted(SPLIT_FILES + [
        "items_in_scope.json", "split_metadata.json", "m1.done"])
    assert read_json(out / "m1.done")["passed"] is True
    assert not (tmp_path / "outputs" / "m1" / "v1.tmp").exists()

    meta = read_json(out / "split_metadata.json")
    assert meta["filter_stats"]["Electronics"] == {
        "total": 62, "dropped_unverified": 1, "dropped_empty": 0, "kept": 61,
        "dropped_unidentifiable": 1}
    assert meta["kcore_stats"]["Electronics"]["users_after"] == 10
    assert meta["phase0"]["cross_category_linked"] is False  # no shared users
    # max_users_per_category=8 -> 24 users selected in total
    assert sum(len(read_json(out / f)) for f in SPLIT_FILES) == 24


def test_filtered_records_never_reach_output(cfg):
    out = run(cfg).output_dir
    text = "".join((out / f).read_text(encoding="utf-8") for f in SPLIT_FILES)

    assert "UNVERIFIED" not in text
    assert "LONELY" not in text
    assert "no-user" not in text


def test_rerun_is_skipped(cfg):
    out = run(cfg).output_dir
    mtimes = {p.name: p.stat().st_mtime_ns for p in out.iterdir()}

    assert run(cfg).output_dir == out
    assert {p.name: p.stat().st_mtime_ns for p in out.iterdir()} == mtimes


def test_leftover_tmp_dir_is_replaced(cfg, tmp_path):
    leftover = tmp_path / "outputs" / "m1" / "v1.tmp"
    leftover.mkdir(parents=True)
    (leftover / "junk.json").write_text("{}")

    out = run(cfg).output_dir
    assert not leftover.exists()
    assert not (out / "junk.json").exists()


def test_validation_failure_leaves_no_final_dir(tmp_path, capsys):
    _write_raw(tmp_path / "raw")
    cfg = _config(tmp_path, min_train_users=1000)

    with pytest.raises(M1ValidationError, match="min_train_users_per_category"):
        run(cfg)
    assert not (tmp_path / "outputs" / "m1" / "v1").exists()

    # same through the CLI: exit code 1 and the report printed as JSON
    config_path = tmp_path / "run_config.json"
    config_path.write_text(json.dumps(cfg.raw))
    assert main(["--config", str(config_path)]) == 1
    assert json.loads(capsys.readouterr().out)["passed"] is False


def test_same_seed_gives_byte_identical_user_files(tmp_path):
    _write_raw(tmp_path / "raw")
    out_a = run(_config(tmp_path, out_name="a")).output_dir
    out_b = run(_config(tmp_path, out_name="b")).output_dir

    for name in SPLIT_FILES + ["items_in_scope.json"]:
        assert (out_a / name).read_bytes() == (out_b / name).read_bytes()


def test_unfinished_final_dir_is_not_overwritten(cfg, tmp_path):
    (tmp_path / "outputs" / "m1" / "v1").mkdir(parents=True)  # exists but no m1.done

    with pytest.raises(RuntimeError, match="without m1.done"):
        run(cfg)


def _write_raw_shared(raw_dir):
    """All 3 categories share the same 10 users. EU0 also has 1 Clothing review,
    which is too few for the Clothing k-core."""
    d = raw_dir / "amazon_reviews_2023"
    d.mkdir(parents=True)
    for c, (cat, name) in enumerate(FILES.items()):
        lines = [_line(f"U{u}", f"{cat[0]}I{i}", ts=c * 1000 + u * 10 + i)
                 for u in range(10) for i in range(6)]
        if cat == "Electronics":
            lines += [_line("EU0", f"EI{i}", ts=5000 + i) for i in range(6)]
        if cat == "Clothing":
            lines.append(_line("EU0", "CI0", ts=6000))
        with gzip.open(d / name, "wt", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(x) for x in lines) + "\n")


def _records(out):
    return [r for f in SPLIT_FILES for r in read_json(out / f)]


def test_linked_users_keep_history_from_every_category(tmp_path):
    """Regression for m1-v1: a user sampled in one category lost the other categories."""
    _write_raw_shared(tmp_path / "raw")
    out = run(_config(tmp_path, max_users_per_category=2)).output_dir
    records = _records(out)

    phase0 = read_json(out / "split_metadata.json")["phase0"]
    assert phase0["cross_category_linked"] is True
    shared = [r for r in records if r["user_id"] != "EU0"]
    assert shared
    for r in shared:
        assert len(r["purchases"]) == 18  # 6 items x 3 categories
        assert {p["category"] for p in r["purchases"]} == set(FILES)
    assert phase0["selected_multi_category_users"] == len(shared)


def test_linked_history_excludes_categories_where_user_failed_k_core(tmp_path):
    _write_raw_shared(tmp_path / "raw")
    out = run(_config(tmp_path, max_users_per_category=None)).output_dir

    eu0 = next(r for r in _records(out) if r["user_id"] == "EU0")
    assert {p["category"] for p in eu0["purchases"]} == {"Electronics"}


def test_not_linked_keeps_only_sampled_categories(tmp_path):
    _write_raw_shared(tmp_path / "raw")
    cfg = _config(tmp_path, max_users_per_category=2, overlap_link_threshold=1.0)
    records = _records(run(cfg).output_dir)

    # EU0 is in one category only, so overlap is 10/11 < 1.0 -> not linked
    assert len(records) == 6  # 2 sampled users x 3 categories, one record each
    assert all({p["category"] for p in r["purchases"]} == {r["category"]} for r in records)

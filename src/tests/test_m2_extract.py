import gzip
import json

import pytest

from src.common.config import parse_config
from src.common.io_utils import iter_jsonl, write_json
from src.m2_factsheet.extract import extract_category, main, run_extract


def _meta(asin, **extra):
    return {"parent_asin": asin, "title": f"Item {asin}", "price": 9.99, **extra}


def _write_gz(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("".join(json.dumps(r) + "\n" for r in records))
    return path


def test_keeps_only_items_in_scope_and_counts_them(tmp_path):
    meta = _write_gz(tmp_path / "meta.jsonl.gz", [_meta("A"), _meta("B"), _meta("C"), {"title": "no id"}])
    out = tmp_path / "out" / "E.jsonl.gz"

    stats = extract_category(meta, {"A", "C", "MISSING"}, out)

    assert [r["parent_asin"] for r in iter_jsonl(out)] == ["A", "C"]
    assert stats == {"lines_read": 4, "in_scope": 3, "found": 2, "not_found": 1, "duplicates": 0}


def test_drops_unused_keys_and_keeps_the_rest_unchanged(tmp_path):
    record = _meta("A", details={"Brand": "ยี่ห้อ"}, features=["x"], description=[])
    meta = _write_gz(tmp_path / "meta.jsonl.gz",
                     [{**record, "images": [1], "videos": [2], "bought_together": None}])
    out = tmp_path / "E.jsonl.gz"

    extract_category(meta, {"A"}, out)
    assert list(iter_jsonl(out)) == [record]


def test_first_record_wins_for_duplicates(tmp_path):
    meta = _write_gz(tmp_path / "meta.jsonl.gz", [_meta("A", v=1), _meta("A", v=2), _meta("A", v=3)])
    out = tmp_path / "E.jsonl.gz"

    stats = extract_category(meta, {"A"}, out)
    assert [r["v"] for r in iter_jsonl(out)] == [1]
    assert (stats["found"], stats["duplicates"]) == (1, 2)


def test_truncated_gzip_raises_and_leaves_no_output(tmp_path):
    meta = _write_gz(tmp_path / "meta.jsonl.gz", [_meta(f"A{i}") for i in range(5000)])
    meta.write_bytes(meta.read_bytes()[:-2000])
    out_dir = tmp_path / "out"

    with pytest.raises(EOFError):
        extract_category(meta, {"A1"}, out_dir / "E.jsonl.gz")
    assert list(out_dir.iterdir()) == []


def test_same_input_gives_identical_bytes(tmp_path):
    meta = _write_gz(tmp_path / "meta.jsonl.gz", [_meta("A"), _meta("B")])
    extract_category(meta, {"A", "B"}, tmp_path / "one.jsonl.gz")
    extract_category(meta, {"B", "A"}, tmp_path / "two.jsonl.gz")
    assert (tmp_path / "one.jsonl.gz").read_bytes() == (tmp_path / "two.jsonl.gz").read_bytes()


# --- run_extract / CLI: paths come from the config ---

@pytest.fixture
def cfg(tmp_path):
    m1 = tmp_path / "outputs" / "m1" / "v2"
    write_json(m1 / "items_in_scope.json", {"item_key": "parent_asin", "items": [
        {"asin": "A", "category": "Electronics"}, {"asin": "B", "category": "Clothing"}]})
    write_json(m1 / "m1.done", {"passed": True})
    _write_gz(tmp_path / "raw" / "amazon_meta_2023" / "e.jsonl.gz", [_meta("A"), _meta("B")])
    return parse_config({
        "run_id": "t", "seed": 1,
        "modules": {"M1": {"version": 2}, "M2": {"metadata_files": {"Electronics": "e.jsonl.gz"}}},
        "data_paths": {"raw": str(tmp_path / "raw"), "outputs": str(tmp_path / "outputs"), "cache": ""},
    })


def test_run_extract_uses_only_the_scope_of_that_category(cfg, tmp_path):
    stats = run_extract(cfg, "Electronics")

    out = tmp_path / "outputs" / "m2" / "extract_m1v2" / "Electronics.jsonl.gz"
    assert [r["parent_asin"] for r in iter_jsonl(out)] == ["A"]  # B is a Clothing item
    assert stats["in_scope"] == 1


def test_finished_category_is_skipped_even_if_raw_file_is_gone(cfg, tmp_path):
    first = run_extract(cfg, "Electronics")
    (tmp_path / "raw" / "amazon_meta_2023" / "e.jsonl.gz").unlink()
    assert run_extract(cfg, "Electronics") == first


def test_output_without_stats_is_redone(cfg, tmp_path):
    out = tmp_path / "outputs" / "m2" / "extract_m1v2" / "Electronics.jsonl.gz"
    out.parent.mkdir(parents=True)
    out.write_bytes(b"left over from a crash")

    run_extract(cfg, "Electronics")
    assert [r["parent_asin"] for r in iter_jsonl(out)] == ["A"]


def test_clear_errors_for_bad_setup(cfg, tmp_path):
    with pytest.raises(ValueError, match="unknown category"):
        run_extract(cfg, "Toys")
    (tmp_path / "outputs" / "m1" / "v2" / "m1.done").unlink()
    with pytest.raises(RuntimeError, match="run M1 first"):
        run_extract(cfg, "Electronics")


def test_wrong_item_key_is_rejected(cfg, tmp_path):
    write_json(tmp_path / "outputs" / "m1" / "v2" / "items_in_scope.json", {"item_key": "asin", "items": []})
    with pytest.raises(ValueError, match="item_key"):
        run_extract(cfg, "Electronics")


def test_cli_prints_stats(cfg, tmp_path, capsys):
    write_json(tmp_path / "run_config.json", cfg.raw)
    assert main(["--config", str(tmp_path / "run_config.json"), "--category", "Electronics"]) == 0
    assert json.loads(capsys.readouterr().out)["found"] == 1

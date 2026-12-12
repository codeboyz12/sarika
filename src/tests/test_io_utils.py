import gzip
import json

import pytest

from src.common.io_utils import ensure_dir, iter_jsonl, read_json, write_json

RECORDS = [{"user_id": "U1", "rating": 5.0}, {"user_id": "U2", "text": "ดีมาก"}]


def _write_lines(path, lines, compress=False):
    content = "\n".join(lines) + "\n"
    if compress:
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write(content)
    else:
        path.write_text(content, encoding="utf-8")


def test_jsonl_and_gz_give_same_records(tmp_path):
    lines = [json.dumps(r, ensure_ascii=False) for r in RECORDS]
    plain = tmp_path / "a.jsonl"
    gz = tmp_path / "a.jsonl.gz"
    _write_lines(plain, lines)
    _write_lines(gz, lines, compress=True)

    assert list(iter_jsonl(plain)) == RECORDS
    assert list(iter_jsonl(gz)) == RECORDS


def test_blank_and_whitespace_lines_are_skipped(tmp_path):
    path = tmp_path / "a.jsonl"
    _write_lines(path, ["", json.dumps(RECORDS[0]), "   ", "\t", json.dumps(RECORDS[1])])

    assert list(iter_jsonl(path)) == RECORDS


def test_malformed_line_reports_line_number(tmp_path):
    path = tmp_path / "bad.jsonl"
    _write_lines(path, [json.dumps(RECORDS[0]), "{not json", json.dumps(RECORDS[1])])

    with pytest.raises(ValueError, match="line 2"):
        list(iter_jsonl(path))


def test_write_then_read_roundtrip_keeps_thai_text(tmp_path):
    path = tmp_path / "out" / "data.json"
    obj = {"title": "หูฟังไร้สาย", "items": [1, 2, 3], "nested": {"ok": True}}

    write_json(path, obj)

    assert read_json(path) == obj
    # ensure_ascii=False: Thai stays readable in the file, not \uXXXX escapes
    assert "หูฟังไร้สาย" in path.read_text(encoding="utf-8")


def test_write_json_leaves_no_tmp_file(tmp_path):
    path = tmp_path / "data.json"

    write_json(path, {"a": 1})
    write_json(path, {"a": 2})  # overwrite also goes through the temp file

    assert read_json(path) == {"a": 2}
    assert [p.name for p in tmp_path.iterdir()] == ["data.json"]


def test_write_json_failure_keeps_old_file_and_no_tmp(tmp_path):
    path = tmp_path / "data.json"
    write_json(path, {"a": 1})

    with pytest.raises(TypeError):
        write_json(path, {"bad": object()})  # not JSON-serializable

    assert read_json(path) == {"a": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["data.json"]


def test_ensure_dir_creates_nested_and_is_idempotent(tmp_path):
    target = tmp_path / "a" / "b" / "c"

    assert ensure_dir(target) == target
    assert ensure_dir(target) == target
    assert target.is_dir()

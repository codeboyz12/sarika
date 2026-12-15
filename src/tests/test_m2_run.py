"""End-to-end test of M2 on small synthetic files (M1 output, metadata, ABO)."""
import gzip
import io
import json
import tarfile

import pytest

from src.common.config import parse_config
from src.common.io_utils import read_json, write_json
from src.m1_ingestion.validate import ValidationReport
from src.m2_factsheet import run as run_module
from src.m2_factsheet.extract import run_extract
from src.m2_factsheet.run import M2ValidationError, main, run

FILES = {"Electronics": "e.jsonl.gz", "Home_and_Kitchen": "h.jsonl.gz"}
SECRET = "SECRET_REVIEW_TEXT"


def _meta(asin, title="Item", **extra):
    return {"parent_asin": asin, "title": title, "price": 10.0, "store": "Acme", "average_rating": 4.0,
            "rating_number": 3, "categories": ["Home"], "features": ["One", "Two"], **extra}


def _setup(tmp, min_fields=5):
    m1 = tmp / "outputs" / "m1" / "v2"
    scope = {"E1": "Electronics", "E2": "Electronics", "H1": "Home_and_Kitchen", "H2": "Home_and_Kitchen"}
    write_json(m1 / "items_in_scope.json", {"item_key": "parent_asin", "items": [
        {"asin": a, "category": c} for a, c in scope.items()]})
    buy = {"user_id": "U_SECRET", "purchases": [
        {"asin": "H1-red", "parent_asin": "H1", "category": "Home_and_Kitchen", "text": SECRET}]}
    for split in ("train", "val", "test"):
        write_json(m1 / f"users_{split}.json", [buy] if split == "train" else [])
    write_json(m1 / "m1.done", {"passed": True})
    raw = tmp / "raw"
    for name, records in [("e.jsonl.gz", [_meta("E1"), _meta("E2", title=" ", price=None)]),
                          ("h.jsonl.gz", [_meta("H1")])]:
        (raw / "amazon_meta_2023").mkdir(parents=True, exist_ok=True)
        (raw / "amazon_meta_2023" / name).write_bytes(gzip.compress(
            "".join(json.dumps(r) + "\n" for r in records).encode(), mtime=0))
    listing = {"item_id": "H1-red", "material": [{"language_tag": "en_US", "value": "Wood"}],
               "color": [{"language_tag": "en_US", "value": "Red"}]}
    data = gzip.compress((json.dumps(listing) + "\n").encode())
    (raw / "abo").mkdir()
    with tarfile.open(raw / "abo" / "abo-listings.tar", "w") as tar:
        info = tarfile.TarInfo("listings/metadata/listings_0.json.gz")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    cfg = parse_config({"run_id": "t", "seed": 1, "modules": {
        "M1": {"version": 2}, "M2": {"version": 1, "min_fields": min_fields, "currency": "USD",
                                     "metadata_files": FILES}},
        "data_paths": {"raw": str(raw), "outputs": str(tmp / "outputs"), "cache": ""}})
    for category in FILES:
        run_extract(cfg, category)
    return cfg


@pytest.fixture
def cfg(tmp_path):
    return _setup(tmp_path)


def test_end_to_end(cfg, tmp_path):
    out = run(cfg).output_dir
    assert out == tmp_path / "outputs" / "m2" / "v1"
    assert read_json(out / "m2.done")["passed"] is True
    assert sorted(p.name for p in (out / "fact_sheets").iterdir()) == ["E1.json", "H1.json"]
    assert not (tmp_path / "outputs" / "m2" / "v1.tmp").exists()

    report = read_json(out / "completeness_report.json")
    assert {(e["asin"], e["reason"]) for e in report["excluded"]} == {("E2", "no_title"), ("H2", "no_metadata")}
    assert report["abo"] == {"status": "used", "total": 2, "matched": 1, "rate": 0.5,
                             "enriched": 1, "enriched_rate": 0.5}
    h1 = read_json(out / "fact_sheets" / "H1.json")["fields"]
    assert [(f["name"], f["value"]) for f in h1.values() if f["source"] == "abo"] == [("material", "Wood")]


def test_no_user_data_in_output(cfg):
    out = run(cfg).output_dir
    text = "".join(p.read_text() for p in out.rglob("*.json"))
    assert "U_SECRET" not in text and SECRET not in text


def test_rerun_is_skipped(cfg):
    out = run(cfg).output_dir
    before = {p: p.stat().st_mtime_ns for p in out.rglob("*")}
    run(cfg)
    assert {p: p.stat().st_mtime_ns for p in out.rglob("*")} == before


def test_same_input_gives_identical_files(tmp_path):
    a, b = run(_setup(tmp_path / "a")).output_dir, run(_setup(tmp_path / "b")).output_dir
    for path in (a / "fact_sheets").iterdir():
        assert path.read_bytes() == (b / "fact_sheets" / path.name).read_bytes()
    assert (a / "fact_sheet_index.json").read_bytes() == (b / "fact_sheet_index.json").read_bytes()


def test_validation_failure_leaves_no_final_dir(cfg, tmp_path, monkeypatch, capsys):
    failing = ValidationReport()
    failing.add("min_fields", False, {})
    monkeypatch.setattr(run_module, "validate_outputs", lambda *args: failing)

    with pytest.raises(M2ValidationError, match="min_fields"):
        run(cfg)
    assert not (tmp_path / "outputs" / "m2" / "v1").exists()
    write_json(tmp_path / "run_config.json", cfg.raw)
    assert main(["--config", str(tmp_path / "run_config.json")]) == 1
    assert json.loads(capsys.readouterr().out)["passed"] is False


def test_missing_m1_or_extract_gives_a_clear_error(cfg, tmp_path):
    (tmp_path / "outputs" / "m2" / "extract_m1v2" / "Electronics.stats.json").unlink()
    with pytest.raises(RuntimeError, match="python -m src.m2_factsheet.extract"):
        run(cfg)
    (tmp_path / "outputs" / "m1" / "v2" / "m1.done").unlink()
    with pytest.raises(RuntimeError, match="run M1 first"):
        run(cfg)


def test_unfinished_final_dir_is_not_overwritten(cfg, tmp_path):
    (tmp_path / "outputs" / "m2" / "v1").mkdir(parents=True)
    with pytest.raises(RuntimeError, match="without m2.done"):
        run(cfg)

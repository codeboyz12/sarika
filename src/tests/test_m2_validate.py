import json

import pytest

from src.common.io_utils import read_json, write_json
from src.m2_factsheet.validate import main, validate_outputs

SCOPE = {"A1": "Clothing", "B2": "Clothing", "C3": "Electronics"}
CHECKS = ["files_present", "every_asin_accounted", "field_ids_unique", "match_rates_recorded",
          "min_fields", "no_empty_values", "has_price_consistent"]


def _sheet(asin, category, price=True, n=5):
    names = (["price"] if price else []) + [f"f{i}" for i in range(n - price)]
    fields = {f"field_{i:02d}": {"name": name, "value": "9.99" if name == "price" else "x",
                                 "source": "amazon_metadata", **({"unit": "USD"} if name == "price" else {})}
              for i, name in enumerate(names, start=1)}
    return {"asin": asin, "title": f"Item {asin}", "category": category, "fields": fields}


def _make_valid(tmp_path):
    """A1 and C3 have fact sheets (A1 with price, C3 without); B2 is excluded."""
    sheets = [_sheet("A1", "Clothing"), _sheet("C3", "Electronics", price=False, n=6)]
    for s in sheets:
        write_json(tmp_path / "fact_sheets" / f"{s['asin']}.json", s)
    write_json(tmp_path / "fact_sheet_index.json", {"items": [
        {"asin": s["asin"], "category": s["category"], "field_count": len(s["fields"]),
         "has_price": s["asin"] == "A1"} for s in sheets]})
    write_json(tmp_path / "completeness_report.json", {
        "abo": {"status": "used", "total": 1, "matched": 0, "rate": 0.0, "enriched": 0, "enriched_rate": 0.0},
        "icecat": {"status": "excluded", "reason": "license"},
        "excluded": [{"asin": "B2", "category": "Clothing", "reason": "no_metadata", "field_count": 0}]})
    return tmp_path


def _edit(path, fn):
    data = read_json(path)
    fn(data)
    write_json(path, data)


def _failed(out, scope=SCOPE):
    return validate_outputs(out, scope).failed()


def test_valid_output_passes_every_check(tmp_path):
    report = validate_outputs(_make_valid(tmp_path), SCOPE)
    assert report.passed, report.failed()
    assert [c["name"] for c in report.checks] == CHECKS


def test_missing_file_stops_early(tmp_path):
    out = _make_valid(tmp_path)
    (out / "fact_sheet_index.json").unlink()
    report = validate_outputs(out, SCOPE)
    assert report.failed() == ["files_present"] and len(report.checks) == 1


def _add_excluded(asin):
    return lambda d: d["excluded"].append({"asin": asin, "category": "Clothing", "reason": "no_metadata"})


@pytest.mark.parametrize("file, change", [
    ("completeness_report.json", _add_excluded("A1")),                     # both in index and excluded
    ("completeness_report.json", lambda d: d["excluded"][0].update(reason="")),
    ("completeness_report.json", _add_excluded("Z9")),                     # not in M1 scope
    ("fact_sheet_index.json", lambda d: d["items"].pop()),                 # C3 file has no index entry
    ("fact_sheets/A1.json", lambda d: d.update(category="Electronics")),
])
def test_asin_not_accounted_for(tmp_path, file, change):
    out = _make_valid(tmp_path)
    _edit(out / file, change)
    assert "every_asin_accounted" in _failed(out)


def test_asin_neither_in_index_nor_excluded(tmp_path):
    assert _failed(_make_valid(tmp_path), {**SCOPE, "D4": "Clothing"}) == ["every_asin_accounted"]


def test_repeated_field_id_key_in_json(tmp_path):
    out = _make_valid(tmp_path)
    path = out / "fact_sheets" / "A1.json"
    text = path.read_text(encoding="utf-8")
    # make field_02 appear twice; a normal json.load would silently keep the last one
    path.write_text(text.replace('"field_03"', '"field_02"'), encoding="utf-8")
    assert _failed(out) == ["field_ids_unique"]


@pytest.mark.parametrize("change", [
    lambda d: d["fields"].update(field_02=d["fields"]["field_01"]),             # same name twice
    lambda d: d.update(fields={"field_02" if k == "field_01" else k: v for k, v in d["fields"].items()}),
])
def test_field_names_or_ids_wrong(tmp_path, change):
    out = _make_valid(tmp_path)
    _edit(out / "fact_sheets" / "A1.json", change)
    assert "field_ids_unique" in _failed(out)


@pytest.mark.parametrize("change", [
    lambda d: d.update(abo={}),
    lambda d: d["abo"].update(rate=None),
    lambda d: d.update(icecat={"status": "not_used"}),
])
def test_match_rates_not_recorded(tmp_path, change):
    out = _make_valid(tmp_path)
    _edit(out / "completeness_report.json", change)
    assert _failed(out) == ["match_rates_recorded"]


def test_too_few_fields(tmp_path):
    out = _make_valid(tmp_path)
    assert validate_outputs(out, SCOPE, min_fields=5).passed          # A1 has exactly 5
    assert validate_outputs(out, SCOPE, min_fields=6).failed() == ["min_fields"]
    _edit(out / "fact_sheet_index.json", lambda d: d["items"][0].update(field_count=99))  # index != file
    assert _failed(out) == ["min_fields"]


@pytest.mark.parametrize("change", [
    lambda d: d["fields"]["field_02"].update(value=""),
    lambda d: d["fields"]["field_02"].update(value=None),
    lambda d: d["fields"]["field_02"].update(unit=None),
    lambda d: d["fields"]["field_02"].pop("source"),
    lambda d: d.update(title=" "),
])
def test_empty_or_null_value(tmp_path, change):
    out = _make_valid(tmp_path)
    _edit(out / "fact_sheets" / "A1.json", change)
    assert _failed(out) == ["no_empty_values"]


@pytest.mark.parametrize("file, change", [
    ("fact_sheet_index.json", lambda d: d["items"][0].update(has_price=False)),
    ("fact_sheet_index.json", lambda d: d["items"][1].update(has_price=True)),
    ("fact_sheets/A1.json", lambda d: d["fields"]["field_01"].update(value="0.00")),  # price not positive
])
def test_has_price_inconsistent(tmp_path, file, change):
    out = _make_valid(tmp_path)
    _edit(out / file, change)
    assert _failed(out) == ["has_price_consistent"]


def test_cli(tmp_path, capsys):
    out = _make_valid(tmp_path / "m2")
    write_json(tmp_path / "m1" / "items_in_scope.json", {"item_key": "parent_asin", "items": [
        {"asin": a, "category": c} for a, c in SCOPE.items()]})

    assert main([str(out), "--m1-dir", str(tmp_path / "m1")]) == 0
    assert json.loads(capsys.readouterr().out)["passed"] is True
    assert main([str(out), "--m1-dir", str(tmp_path / "m1"), "--min-fields", "9"]) == 1

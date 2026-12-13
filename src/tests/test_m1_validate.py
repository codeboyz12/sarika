import json

import pytest

from src.common.io_utils import read_json, write_json
from src.m1_ingestion.validate import main, validate_outputs

CATEGORIES = ("Electronics", "Clothing")
MIN = 3  # small min_train_users so the fixtures stay tiny


def _purchase(item, cat, verified=True):
    return {"review_id": f"r-{item}", "asin": f"{item}-v", "parent_asin": item,
            "category": cat, "rating": 5.0, "title": "", "text": "ok", "timestamp": 1,
            "verified_purchase": verified}


def _user(uid, cat, n_items=2):
    return {"user_id": uid, "purchases": [_purchase(f"{cat}-{uid}-{i}", cat) for i in range(n_items)]}


def _make_valid(tmp_path):
    """A small, fully valid M1 output directory: MIN train users per category."""
    users = {
        "train": [_user(f"T{c}{i}", cat) for c, cat in enumerate(CATEGORIES) for i in range(MIN)],
        "val": [_user("V1", "Electronics")],
        "test": [_user("X1", "Clothing")],
    }
    for split, records in users.items():
        write_json(tmp_path / f"users_{split}.json", records)
    items = sorted({(p["parent_asin"], p["category"])
                    for records in users.values() for r in records for p in r["purchases"]})
    write_json(tmp_path / "items_in_scope.json",
               {"item_key": "parent_asin", "items": [{"asin": a, "category": c} for a, c in items]})
    write_json(tmp_path / "split_metadata.json", {
        "seed": 42, "split_date": "2026-12-12T10:00:00Z", "k_core": 5,
        "filter_stats": {cat: {"total": 1} for cat in CATEGORIES},
        "phase0": {"overlap_rate": 0.01, "cross_category_linked": False},
    })
    return tmp_path


def _edit(path, fn):
    data = read_json(path)
    fn(data)
    write_json(path, data)


def _check(report, name):
    return next(c for c in report.checks if c["name"] == name)


def test_valid_output_passes_every_check(tmp_path):
    report = validate_outputs(_make_valid(tmp_path), min_train_users=MIN)

    assert report.passed, report.failed()
    assert [c["name"] for c in report.checks] == [
        "files_present", "splits_disjoint", "min_train_users_per_category",
        "verified_ratio", "metadata_seed_and_date", "phase0_recorded", "items_cover_purchases",
    ]


def test_user_in_train_and_test_fails(tmp_path):
    out = _make_valid(tmp_path)
    _edit(out / "users_test.json", lambda d: d.append(_user("T10", "Clothing")))  # T10 is in train

    report = validate_outputs(out, min_train_users=MIN)
    assert report.failed() == ["splits_disjoint"]
    assert _check(report, "splits_disjoint")["detail"]["train&test"] == 1


def test_train_users_below_min_fails(tmp_path):
    out = _make_valid(tmp_path)
    assert validate_outputs(out, min_train_users=MIN).passed           # exactly MIN -> pass
    report = validate_outputs(out, min_train_users=MIN + 1)            # MIN - 1 relative -> fail
    assert report.failed() == ["min_train_users_per_category"]


def test_category_with_no_train_users_fails(tmp_path):
    out = _make_valid(tmp_path)
    _edit(out / "split_metadata.json", lambda d: d["filter_stats"].update({"Home_and_Kitchen": {}}))

    report = validate_outputs(out, min_train_users=MIN)
    assert report.failed() == ["min_train_users_per_category"]
    assert _check(report, "min_train_users_per_category")["detail"]["counts"]["Home_and_Kitchen"] == 0


@pytest.mark.parametrize("unverified, passed", [(1, False), (0, True)])
def test_verified_ratio_must_be_above_95_percent(tmp_path, unverified, passed):
    # 20 purchases in total; 1 unverified -> exactly 95% -> must fail (needs > 95%)
    out = _make_valid(tmp_path)
    records = [_user(f"T0{i}", "Electronics", n_items=4) for i in range(5)]  # 20 purchases
    for p in records[0]["purchases"][:unverified]:
        p["verified_purchase"] = False
    write_json(out / "users_train.json", records)
    write_json(out / "users_val.json", [])
    write_json(out / "users_test.json", [])
    _edit(out / "split_metadata.json", lambda d: d.update(filter_stats={"Electronics": {}}))
    _edit(out / "items_in_scope.json", lambda d: d.update(items=[
        {"asin": p["parent_asin"], "category": "Electronics"} for r in records for p in r["purchases"]]))

    report = validate_outputs(out, min_train_users=MIN)
    assert _check(report, "verified_ratio")["passed"] is passed
    assert report.passed is passed


@pytest.mark.parametrize("change", [
    lambda d: d.pop("seed"),
    lambda d: d.update(seed="42"),
    lambda d: d.pop("split_date"),
    lambda d: d.update(split_date="12/12/2026"),
])
def test_metadata_without_seed_or_valid_date_fails(tmp_path, change):
    out = _make_valid(tmp_path)
    _edit(out / "split_metadata.json", change)

    assert validate_outputs(out, min_train_users=MIN).failed() == ["metadata_seed_and_date"]


@pytest.mark.parametrize("change", [
    lambda d: d.pop("phase0"),
    lambda d: d["phase0"].pop("overlap_rate"),
    lambda d: d["phase0"].update(cross_category_linked=None),
])
def test_missing_phase0_fails(tmp_path, change):
    out = _make_valid(tmp_path)
    _edit(out / "split_metadata.json", change)

    assert validate_outputs(out, min_train_users=MIN).failed() == ["phase0_recorded"]


def test_purchase_item_not_in_scope_fails(tmp_path):
    out = _make_valid(tmp_path)
    _edit(out / "items_in_scope.json", lambda d: d["items"].pop(0))

    report = validate_outputs(out, min_train_users=MIN)
    assert report.failed() == ["items_cover_purchases"]
    assert _check(report, "items_cover_purchases")["detail"]["missing_count"] == 1


def test_missing_file_fails_without_crashing(tmp_path):
    out = _make_valid(tmp_path)
    (out / "users_val.json").unlink()

    report = validate_outputs(out, min_train_users=MIN)
    assert not report.passed
    assert report.checks == [
        {"name": "files_present", "passed": False, "detail": {"missing": ["users_val.json"]}}
    ]


def test_cli_exit_code_and_json_output(tmp_path, capsys):
    out = _make_valid(tmp_path)

    assert main([str(out), "--min-train-users", str(MIN)]) == 0
    assert json.loads(capsys.readouterr().out)["passed"] is True

    assert main([str(out), "--min-train-users", "1000"]) == 1
    assert json.loads(capsys.readouterr().out)["passed"] is False


def _link(out, expected):
    """Mark the output as linked, with `expected` multi-category users recorded by run.py."""
    _edit(out / "split_metadata.json", lambda d: d["phase0"].update(
        cross_category_linked=True, selected_multi_category_users=expected))


def test_linked_output_with_full_history_passes(tmp_path):
    out = _make_valid(tmp_path)
    _link(out, expected=1)
    extra = _purchase("Clothing-T00-extra", "Clothing")  # T00 is an Electronics user
    _edit(out / "users_train.json", lambda d: d[0]["purchases"].append(extra))
    _edit(out / "items_in_scope.json", lambda d: d["items"].append(
        {"asin": extra["parent_asin"], "category": "Clothing"}))

    report = validate_outputs(out, min_train_users=MIN)
    assert report.passed, report.failed()
    assert _check(report, "cross_category_history_kept")["detail"] == {
        "expected_users": 1, "actual_users": 1}


@pytest.mark.parametrize("expected", [1, None])  # history lost (the m1-v1 bug) / not recorded
def test_linked_output_without_cross_category_history_fails(tmp_path, expected):
    out = _make_valid(tmp_path)
    _link(out, expected)

    report = validate_outputs(out, min_train_users=MIN)
    assert report.failed() == ["cross_category_history_kept"]

"""Check the finished annotations and export gold.json (annotator design §6).

Checks: every item finished, null consistent, evidence valid. Only when all pass are
gold.json, export_report.json and {set_id}.done written. The report holds intra-rater
agreement on the repeated users, time spent and the null rate per field.
"""
import argparse
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from src.annotation import store
from src.annotation.server import load_app
from src.common.config import get_git_commit, load_config
from src.common.io_utils import write_json
from src.m3_persona.layer2 import FIELDS

Answers = Mapping[int, Mapping[str, Any]]


def needed(items: List[Mapping[str, Any]], answers: Answers) -> List[Mapping[str, Any]]:
    """Items that must be finished: all but repeats of a skipped user (same rule as the UI)."""
    skipped = {i["user_id"] for i in items
               if i["repeat_of"] is None and (answers.get(i["index"]) or {}).get("status") == "skipped"}
    return [i for i in items if i["repeat_of"] not in skipped]


def check_complete(items, answers: Answers, n_gold: int) -> List[str]:
    problems = [f"item {i['index']}: " + "; ".join(store.is_complete(answers.get(i["index"]))[1])
                for i in needed(items, answers) if not store.is_complete(answers.get(i["index"]))[0]]
    done = sum(1 for i in items if i["repeat_of"] is None
               and (answers.get(i["index"]) or {}).get("status") == "done")
    if done < n_gold:
        problems.append(f"only {done} gold users done, need {n_gold}")
    return problems


def _done(items, answers: Answers):
    return [(i, answers[i["index"]]) for i in items if (answers.get(i["index"]) or {}).get("status") == "done"]


def check_nulls(items, answers: Answers) -> List[str]:
    """null <-> no evidence and confidence low."""
    problems = []
    for item, a in _done(items, answers):
        for f in FIELDS:
            e = a["fields"][f]
            if (e["value"] is None) != (not e["evidence"]) or (e["value"] is None and e["confidence"] != "low"):
                problems.append(f"item {item['index']} {f}: null must mean no evidence and confidence low")
    return problems


def check_evidence(items, answers: Answers, reviews: Mapping[str, List[Mapping[str, Any]]]) -> List[str]:
    """Quotes come from reviews shown, sit exactly at start:end, and the target review was never shown."""
    problems = []
    for item in items:
        if item["target_review_id"] in item["review_ids_shown"]:
            problems.append(f"item {item['index']}: target review was shown")
    for item, a in _done(items, answers):
        by_id = {r["review_id"]: r for r in reviews[item["user_id"]]}
        for f in FIELDS:
            for ev in a["fields"][f]["evidence"]:
                review = by_id.get(ev["review_id"]) if ev["review_id"] in item["review_ids_shown"] else None
                text = review[ev.get("part", "text")] if review else ""
                if review is None or text[ev["start"]:ev["end"]] != ev["quote"]:
                    problems.append(f"item {item['index']} {f}: bad evidence {ev['review_id']} {ev['quote'][:30]!r}")
    return problems


def f1(a: set, b: set) -> float:
    """F1 of two sets of review ids; two empty sets agree fully."""
    return 1.0 if not a and not b else 2 * len(a & b) / (len(a) + len(b))


def agreement(items, answers: Answers) -> Dict[str, Any]:
    """Intra-rater agreement between each repeat and its first answer (both must be done).

    null_agreement: share of (pair, field) where both are null or both are not.
    review_f1: mean F1 of cited review ids over (pair, field) where both gave a value.
    """
    first = {i["user_id"]: answers.get(i["index"]) for i in items if i["repeat_of"] is None}
    pairs, null_same, f1s = [], [], []
    for item in items:
        a, b = first.get(item["repeat_of"]), answers.get(item["index"])
        if item["repeat_of"] is None or not a or not b or a["status"] != "done" or b["status"] != "done":
            continue
        row = {"user_id": item["repeat_of"], "fields": {}}
        for f in FIELDS:
            ea, eb = a["fields"][f], b["fields"][f]
            same = (ea["value"] is None) == (eb["value"] is None)
            score = f1({e["review_id"] for e in ea["evidence"]}, {e["review_id"] for e in eb["evidence"]})
            null_same.append(same)
            if ea["value"] is not None and eb["value"] is not None:
                f1s.append(score)
            row["fields"][f] = {"null_agree": same, "review_f1": round(score, 4),
                                "values": [ea["value"], eb["value"]]}
        pairs.append(row)
    return {"pairs": len(pairs),
            "null_agreement": round(sum(null_same) / len(null_same), 4) if null_same else None,
            "review_f1": round(statistics.mean(f1s), 4) if f1s else None, "per_pair": pairs}


def summary(items, answers: Answers) -> Dict[str, Any]:
    finished = [answers[i["index"]] for i in items if i["index"] in answers]
    seconds = [a.get("seconds_spent") or 0 for a in finished if a["status"] == "done"]
    gold = [a for i, a in _done(items, answers) if i["repeat_of"] is None]
    return {"done": len(gold), "skipped": sum(1 for a in finished if a["status"] == "skipped"),
            "reserve_used": sum(1 for i in items if i.get("replaces")),
            "seconds_total": sum(a.get("seconds_spent") or 0 for a in finished),
            "seconds_median_per_item": statistics.median(seconds) if seconds else None,
            "null_rate": {f: round(sum(a["fields"][f]["value"] is None for a in gold) / len(gold), 4)
                          if gold else None for f in FIELDS}}


def gold_records(items, answers: Answers) -> List[Dict[str, Any]]:
    """One record per gold user done (no repeats), in the shape M3 Layer 2 produces."""
    out = []
    for item, a in _done(items, answers):
        if item["repeat_of"] is None:
            out.append({"user_id": item["user_id"], "target_review_id": item["target_review_id"],
                        "target_asin": item["target_asin"], "layer2_review_ids": item["review_ids_shown"],
                        "layer2": {f: {"value": a["fields"][f]["value"], "confidence": a["fields"][f]["confidence"],
                                       "evidence": [{"review_id": e["review_id"], "quote": e["quote"]}
                                                    for e in a["fields"][f]["evidence"]]} for f in FIELDS}})
    return out


def run_checks(manifest, items, answers: Answers, reviews) -> Dict[str, List[str]]:
    n_gold = sum(1 for i in manifest["items"] if i["repeat_of"] is None)
    wrong_codebook = [f"item {i}: codebook {a.get('codebook_version')}" for i, a in answers.items()
                      if a.get("codebook_version") != manifest["codebook_version"]]
    return {"complete": check_complete(items, answers, n_gold), "null_consistent": check_nulls(items, answers),
            "evidence_valid": check_evidence(items, answers, reviews), "codebook": wrong_codebook}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Check annotations and export gold.json")
    parser.add_argument("--config", type=Path, required=True)
    app = load_app(parser.parse_args(argv).config)
    set_id, set_dir, manifest = app.manifest["set_id"], app.set_dir, app.manifest
    if (set_dir / f"{set_id}.done").exists():
        print(f"{set_id} already exported, not overwriting", file=sys.stderr)
        return 0
    items = store.active_items(manifest, store.load_all(set_dir, manifest["items"]))
    answers = store.load_all(set_dir, items)
    checks = run_checks(manifest, items, answers, app.reviews)
    failed = {k: v for k, v in checks.items() if v}
    for name, problems in failed.items():
        print(f"FAIL {name}: {len(problems)} problem(s)", *problems[:20], sep="\n  ")
    if failed:
        return 1
    meta = {k: manifest[k] for k in ("set_id", "split", "seed", "codebook_version", "annotator",
                                     "m1_version", "m2_version", "max_review_chars")}
    meta.update(manifest_git_commit=manifest["git_commit"], export_git_commit=get_git_commit(),
                exported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    records = gold_records(items, answers)
    write_json(set_dir / "gold.json", {**meta, "users": records})
    write_json(set_dir / "export_report.json", {**meta, "checks": {k: "pass" for k in checks},
                                                **summary(items, answers), "agreement": agreement(items, answers)})
    (set_dir / f"{set_id}.done").write_text(meta["exported_at"] + "\n")
    print(f"exported {len(records)} gold users to {set_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Read and write annotation answers (annotator design §5). File I/O kept small and explicit.

One JSON file per item holds the latest answer (a repeat gets `{user_id}.repeat.json`),
written atomically; every save is also appended to events.jsonl, which is never rewritten.

Answer shape (the browser sends it, the server checks quotes before calling save):
  {"codebook_version", "annotator", "status": "in_progress" | "done" | "skipped",
   "skip_reason": str | None, "seconds_spent": int,
   "fields": {field: {"value": str | None, "confidence": "high"|"medium"|"low",
                      "evidence": [{"review_id", "quote", "start", "end"}]}}}
A field with no evidence (key N) is {"value": None, "confidence": "low", "evidence": []}, as in M3 Layer 2.
"""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from src.common.io_utils import read_json, write_json
from src.m3_persona.layer2 import CONFIDENCE, FIELDS

STATUSES = ("in_progress", "done", "skipped")
_LOCK = threading.Lock()  # the server saves from several threads


def answer_path(set_dir: Path, item: Mapping[str, Any]) -> Path:
    suffix = ".repeat.json" if item["repeat_of"] else ".json"
    return Path(set_dir) / "annotations" / f"{item['user_id']}{suffix}"


def load(set_dir: Path, item: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    path = answer_path(set_dir, item)
    return read_json(path) if path.exists() else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(set_dir: Path, item: Mapping[str, Any], answer: Mapping[str, Any],
         saved_at: Optional[str] = None) -> Dict[str, Any]:
    """Write the latest answer atomically, then append it to events.jsonl. Returns the stored record."""
    if answer.get("status") not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    record = {"index": item["index"], "user_id": item["user_id"], "repeat_of": item["repeat_of"],
              "target_asin": item["target_asin"], "saved_at": saved_at or _now(), **answer}
    with _LOCK:
        write_json(answer_path(set_dir, item), record)  # tmp file + os.replace: old file survives a failure
        with open(Path(set_dir) / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return record


def field_problem(entry: Any) -> Optional[str]:
    """Why one field is not finished, or None if it is."""
    if not isinstance(entry, dict) or "value" not in entry:
        return "not answered"
    if entry["value"] is None:  # marked "no evidence"
        ok = not entry.get("evidence") and entry.get("confidence") == "low"
        return None if ok else "null needs no evidence and low confidence"
    if not (isinstance(entry["value"], str) and entry["value"].strip()):
        return "no value"
    if not entry.get("evidence"):
        return "no evidence"
    if entry.get("confidence") not in CONFIDENCE:
        return "no confidence"
    return None


def is_complete(answer: Optional[Mapping[str, Any]]) -> Tuple[bool, List[str]]:
    """(finished, what is missing). Skipped needs a reason; done needs all four fields finished."""
    if not answer:
        return False, ["not started"]
    if answer.get("status") == "skipped":
        reason = answer.get("skip_reason")
        return (True, []) if isinstance(reason, str) and reason.strip() else (False, ["skip reason"])
    fields = answer.get("fields") or {}
    missing = [f"{f}: {p}" for f in FIELDS if (p := field_problem(fields.get(f))) is not None]
    if answer.get("status") != "done" and not missing:
        missing = ["not marked done"]
    return not missing, missing


def active_items(manifest: Mapping[str, Any], answers: Mapping[int, Any]) -> List[Dict[str, Any]]:
    """Manifest items plus one reserve user per skipped gold item (same stratum first).

    `answers` maps item index -> saved answer. Reserve items get indexes after the manifest items,
    so the list only grows and earlier indexes never change.
    """
    items = [dict(i) for i in manifest["items"]]
    unused = [dict(r) for r in manifest["reserve"]]
    k = 0
    while k < len(items):
        item = items[k]
        answer = answers.get(item["index"])
        if item["repeat_of"] is None and answer and answer.get("status") == "skipped" and unused:
            pick = next((r for r in unused if r["stratum"] == item["stratum"]), unused[0])
            unused.remove(pick)
            pick["index"] = len(items)
            pick["replaces"] = item["user_id"]
            items.append(pick)
        k += 1
    return items


def next_incomplete(items: List[Mapping[str, Any]], answers: Mapping[int, Any]) -> Optional[int]:
    """Index of the first unfinished item, or None when all are finished.

    A repeat whose first copy was skipped is not needed.
    """
    skipped = {i["user_id"] for i in items
               if i["repeat_of"] is None and (answers.get(i["index"]) or {}).get("status") == "skipped"}
    for item in items:
        if item["repeat_of"] in skipped:
            continue
        if not is_complete(answers.get(item["index"]))[0]:
            return item["index"]
    return None


def load_all(set_dir: Path, items: List[Mapping[str, Any]]) -> Dict[int, Dict[str, Any]]:
    return {i["index"]: a for i in items if (a := load(set_dir, i)) is not None}

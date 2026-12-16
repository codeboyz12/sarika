"""Local HTTP server for the annotator (annotator design §7). Standard library only.

API:
  GET /api/manifest   -> codebook, field definitions, and per-item progress (no user ids)
  GET /api/item/{i}   -> the reviews shown for item i + this item's own saved answer
  PUT /api/item/{i}   -> check and save an answer (store.save), returns the next item
Other paths serve files from static/. Blind: a repeat never sees the first answer or learns it is one.
"""
import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from src.annotation import store
from src.common.config import load_config
from src.common.io_utils import read_json
from src.m3_persona.layer2 import FIELD_DEFINITIONS, FIELDS, select_reviews

STATIC_DIR = Path(__file__).parent / "static"
MAX_BODY = 1_000_000
Reply = Tuple[int, Any]


class App:
    """Request logic, separate from HTTP. `reviews` maps user_id -> reviews shown (layer2._shown)."""

    def __init__(self, set_dir: Path, manifest: Mapping[str, Any],
                 reviews: Mapping[str, List[Dict[str, Any]]], titles: Mapping[str, str],
                 example: Optional[Mapping[str, Any]] = None):
        self.set_dir, self.manifest, self.reviews, self.titles = Path(set_dir), manifest, reviews, titles
        self.example = example  # a worked answer for a user outside the set (example.json), read-only

    def _state(self):
        # Reserve users depend only on which manifest items were skipped.
        items = store.active_items(self.manifest, store.load_all(self.set_dir, self.manifest["items"]))
        return items, store.load_all(self.set_dir, items)

    def get_manifest(self) -> Reply:
        items, answers = self._state()
        rows = [{"index": i["index"], "status": (answers.get(i["index"]) or {}).get("status"),
                 "complete": store.is_complete(answers.get(i["index"]))[0]} for i in items]
        return 200, {"set_id": self.manifest["set_id"], "annotator": self.manifest["annotator"],
                     "codebook_version": self.manifest["codebook_version"], "fields": list(FIELDS),
                     "definitions": FIELD_DEFINITIONS, "items": rows,
                     "next": store.next_incomplete(items, answers)}

    def _find(self, index: int):
        items, answers = self._state()
        found = next((i for i in items if i["index"] == index), None)
        return found, items, answers

    def _shown(self, user_id: str) -> List[Dict[str, Any]]:
        return [{**r, "product": self.titles.get(r["parent_asin"], "unknown")} for r in self.reviews[user_id]]

    def get_example(self) -> Reply:
        if self.example is None:
            return 404, {"error": "no example"}
        return 200, {"reviews": self._shown(self.example["user_id"]),
                     "answer": {"fields": self.example["fields"]}, "notes": self.example.get("notes", {})}

    def get_item(self, index: int) -> Reply:
        item, items, answers = self._find(index)
        if item is None:
            return 404, {"error": "no such item"}
        shown = self._shown(item["user_id"])
        saved = answers.get(index)
        answer = {k: saved.get(k) for k in ("status", "skip_reason", "seconds_spent", "fields",
                                            "saved_at")} if saved else None
        return 200, {"index": index, "position": items.index(item) + 1, "total": len(items),
                     "reviews": shown, "answer": answer}

    def put_item(self, index: int, body: Any) -> Reply:
        item, _, _ = self._find(index)
        if item is None:
            return 404, {"error": "no such item"}
        if (problem := self.check(item, body)):
            return 400, {"error": problem}
        answer = {**body, "codebook_version": self.manifest["codebook_version"],
                  "annotator": self.manifest["annotator"]}
        try:
            saved = store.save(self.set_dir, item, answer)
        except ValueError as e:
            return 400, {"error": str(e)}
        items, answers = self._state()
        complete, missing = store.is_complete(saved)
        return 200, {"saved_at": saved["saved_at"], "complete": complete, "missing": missing,
                     "next": store.next_incomplete(items, answers)}

    def check(self, item: Mapping[str, Any], body: Any) -> Optional[str]:
        """Why the answer is malformed, or None. Every quote must sit exactly at start:end."""
        if not isinstance(body, dict) or not isinstance(body.get("fields", {}), dict):
            return "answer must be an object with a fields object"
        by_id = {r["review_id"]: r for r in self.reviews[item["user_id"]]}
        for field, entry in body.get("fields", {}).items():
            if field not in FIELDS or not isinstance(entry, dict):
                return f"unknown field {field}"
            for ev in entry.get("evidence") or []:
                review = by_id.get(ev.get("review_id")) if isinstance(ev, dict) else None
                part = ev.get("part", "text") if review else None
                if review is None or part not in ("title", "text"):
                    return f"{field}: evidence not from a review shown"
                start, end = ev.get("start"), ev.get("end")
                if not (isinstance(start, int) and isinstance(end, int)
                        and 0 <= start < end and review[part][start:end] == ev.get("quote")):
                    return f"{field}: quote does not match the review at start:end"
        return None


def make_handler(app: App, static_dir: Path):
    root = static_dir.resolve()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: Any, ctype: str = "application/json") -> None:
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _index(self) -> Optional[int]:
            tail = self.path.split("?")[0][len("/api/item/"):]
            return int(tail) if tail.isdigit() else None

        def do_GET(self) -> None:
            path = self.path.split("?")[0]
            if path == "/api/manifest":
                return self._send(*app.get_manifest())
            if path == "/api/example":
                return self._send(*app.get_example())
            if path.startswith("/api/item/"):
                i = self._index()
                return self._send(*(app.get_item(i) if i is not None else (404, {"error": "bad index"})))
            target = (root / (path.lstrip("/") or "index.html")).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                return self._send(404, {"error": "not found"})
            types = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
            self._send(200, target.read_bytes(), types.get(target.suffix, "application/octet-stream"))

        def do_PUT(self) -> None:
            i = self._index() if self.path.startswith("/api/item/") else None
            length = int(self.headers.get("Content-Length") or 0)
            if i is None or length > MAX_BODY:
                return self._send(404 if i is None else 413, {"error": "bad request"})
            try:
                body = json.loads(self.rfile.read(length) or b"null")
            except json.JSONDecodeError:
                return self._send(400, {"error": "body is not JSON"})
            self._send(*app.put_item(i, body))

        def log_message(self, *args: Any) -> None:  # keep the console quiet
            pass

    return Handler


def load_app(config_path: Path) -> App:
    """Read the manifest, rebuild each user's reviews with M3's select_reviews, and check they match."""
    config = load_config(config_path)
    ann, out = config.module("ANNOTATION"), config.path("outputs")
    set_dir = out / "annotation" / ann["set_id"]
    manifest = read_json(set_dir / "manifest.json")
    wanted = {i["user_id"]: i for i in manifest["items"] + manifest["reserve"]}
    example = read_json(set_dir / "example.json") if (set_dir / "example.json").exists() else None
    if example is not None:
        if example["user_id"] in wanted:
            raise ValueError("example.json must use a user outside the set, or it gives away a gold answer")
        wanted[example["user_id"]] = example
    reviews: Dict[str, List[Dict[str, Any]]] = {}
    for user in read_json(out / "m1" / f"v{manifest['m1_version']}" / "users_train.json"):
        item = wanted.get(user["user_id"])
        if item is None:
            continue
        target = next(p for p in user["purchases"] if p["review_id"] == item["target_review_id"])
        shown, _ = select_reviews(user["purchases"], target, manifest["max_review_chars"])
        if [r["review_id"] for r in shown] != item["review_ids_shown"]:
            raise ValueError(f"reviews for {user['user_id']} differ from manifest")
        reviews[user["user_id"]] = shown
    if set(reviews) != set(wanted):
        raise ValueError("some manifest users are missing from users_train.json")
    titles = {}
    sheets = out / "m2" / f"v{manifest['m2_version']}" / "fact_sheets"
    for asin in {r["parent_asin"] for rs in reviews.values() for r in rs}:
        if (sheets / f"{asin}.json").exists():
            titles[asin] = read_json(sheets / f"{asin}.json")["title"]
    app = App(set_dir, manifest, reviews, titles, example)
    if example is not None and (problem := app.check(example, example)):
        raise ValueError(f"example.json: {problem}")
    return app


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run the annotation UI on this machine")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1",
                        help="0.0.0.0 only inside Docker, with -p 127.0.0.1:PORT:PORT")
    args = parser.parse_args(argv)
    app = load_app(args.config)
    port = load_config(args.config).module("ANNOTATION")["port"]
    server = ThreadingHTTPServer((args.host, port), make_handler(app, STATIC_DIR))
    print(f"annotator on http://localhost:{port} ({len(app.manifest['items'])} items)")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())

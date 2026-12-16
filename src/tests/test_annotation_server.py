"""Tests for src/annotation/server.py (annotator task A03): a real server on a random port."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from src.annotation.server import App, make_handler
from src.m3_persona.layer2 import FIELDS


def review(rid, text):
    return {"review_id": rid, "parent_asin": "P" + rid, "category": "Electronics", "rating": 5.0,
            "timestamp": 1, "title": "Nice " + rid, "text": text}


def item(index, user, repeat_of=None):
    return {"index": index, "user_id": user, "repeat_of": repeat_of, "target_asin": "T" + user,
            "stratum": "Electronics|short", "review_ids_shown": ["r" + user]}


@pytest.fixture
def server(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<h1>annotator</h1>")
    (tmp_path / "secret.txt").write_text("do not serve")
    manifest = {"set_id": "gold_test", "annotator": "A1", "codebook_version": "v1",
                "items": [item(0, "U1"), item(1, "U2"), item(2, "U1", repeat_of="U1")],
                "reserve": [item(-1, "R1")]}
    reviews = {u: [review("r" + u, "Very light and easy to pack.")] for u in ("U1", "U2", "R1")}
    app = App(tmp_path / "set", manifest, reviews, {"PrU1": "Travel bag"})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, static))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def call(base, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method="PUT" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return r.status, json.loads(raw) if r.headers["Content-Type"] == "application/json" else raw
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def answer(user="U1", quote="light and easy", start=5):
    ev = [{"review_id": "r" + user, "part": "text", "quote": quote, "start": start,
           "end": start + len(quote)}]
    return {"status": "done", "skip_reason": None, "seconds_spent": 30,
            "fields": {f: {"value": "lightweight", "confidence": "high", "evidence": ev}
                       for f in FIELDS}}


def test_manifest_and_item(server):
    status, m = call(server, "/api/manifest")
    assert status == 200 and m["next"] == 0 and list(m["fields"]) == list(FIELDS)
    assert [r["index"] for r in m["items"]] == [0, 1, 2]
    assert "user_id" not in json.dumps(m["items"])
    status, it = call(server, "/api/item/0")
    assert status == 200 and it["answer"] is None and it["total"] == 3
    assert it["reviews"][0]["product"] == "Travel bag" and "user_id" not in it


def test_put_then_get_returns_saved_answer(server):
    status, res = call(server, "/api/item/0", answer())
    assert status == 200 and res["complete"] and res["next"] == 1
    _, it = call(server, "/api/item/0")
    assert it["answer"]["status"] == "done"
    assert it["answer"]["fields"]["dislikes"]["evidence"][0]["quote"] == "light and easy"


def test_repeat_does_not_see_first_answer(server):
    call(server, "/api/item/0", answer())
    status, it = call(server, "/api/item/2")
    assert status == 200 and it["answer"] is None and "repeat" not in json.dumps(it)


def test_quote_must_match_text_at_offsets(server):
    assert call(server, "/api/item/0", answer(start=6))[0] == 400
    assert call(server, "/api/item/0", answer(quote="heavy"))[0] == 400
    assert call(server, "/api/item/0", answer(user="U2"))[0] == 400  # review not shown to U1
    _, it = call(server, "/api/item/0")
    assert it["answer"] is None


def test_skip_brings_in_reserve(server):
    assert call(server, "/api/item/1", {"status": "skipped", "skip_reason": "spam"})[0] == 200
    _, m = call(server, "/api/manifest")
    assert [r["index"] for r in m["items"]] == [0, 1, 2, 3]
    assert call(server, "/api/item/3")[0] == 200


def test_bad_requests(server):
    assert call(server, "/api/item/9")[0] == 404
    assert call(server, "/api/item/abc")[0] == 404
    assert call(server, "/api/item/0", {"status": "finished"})[0] == 400
    assert call(server, "/api/item/0", {"fields": {"color": {}}})[0] == 400


def test_static_and_path_traversal(server):
    status, body = call(server, "/")
    assert status == 200 and b"annotator" in body
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/static/../../secret.txt", "/nope.js"):
        assert call(server, path)[0] == 404


def test_example_is_404_without_example_json(server):
    assert call(server, "/api/example")[0] == 404


def test_example_returns_reviews_answer_and_notes(tmp_path):
    manifest = {"set_id": "gold_test", "annotator": "A1", "codebook_version": "v1", "items": [], "reserve": []}
    example = {"user_id": "E1", **answer("E1"), "notes": {"dislikes": "why null"}}
    app = App(tmp_path, manifest, {"E1": [review("rE1", "Very light and easy to pack.")]}, {}, example)
    assert app.check(example, example) is None  # load_app refuses an example whose quotes do not match
    status, body = app.get_example()
    assert status == 200 and body["reviews"][0]["product"] == "unknown"
    assert body["answer"]["fields"]["dislikes"]["value"] == "lightweight"
    assert body["notes"] == {"dislikes": "why null"}
    assert app.check(example, answer("E1", quote="heavy")) is not None

"""Tests for the annotator UI files (annotator task A04b).

There is no JS engine in the image, so check_js is a small scanner: it skips strings, template
literals (with nested ${...}), comments and regex literals, then checks that brackets pair up.
It catches the usual breakage from editing (a lost brace, an unclosed string or template).
"""
import re
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from src.annotation.server import STATIC_DIR, App, make_handler

REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^") | {""}  # a "/" after these starts a regex, not a division
CREATED_BY_JS = {"prev", "skip"}  # buttons app.js adds to the header


def _skip_string(src: str, i: int, quote: str) -> int:
    i += 1
    while i < len(src) and src[i] != quote:
        if src[i] == "\n":
            raise ValueError(f"unterminated string at {i}")
        i += 2 if src[i] == "\\" else 1
    if i >= len(src):
        raise ValueError("unterminated string")
    return i + 1


def _skip_template(src: str, i: int, stack: list) -> int:
    """Scan template text from i to the closing backtick or the next ${ (pushed on the stack)."""
    while i < len(src):
        if src[i] == "\\":
            i += 2
        elif src[i] == "`":
            return i + 1
        elif src.startswith("${", i):
            stack.append("${")
            return i + 2
        else:
            i += 1
    raise ValueError("unterminated template literal")


def _skip_regex(src: str, i: int) -> int:
    i, in_class = i + 1, False
    while i < len(src) and (in_class or src[i] != "/"):
        if src[i] == "\n":
            raise ValueError(f"unterminated regex at {i}")
        if src[i] == "\\":
            i += 1
        elif src[i] in "[]":
            in_class = src[i] == "["
        i += 1
    if i >= len(src):
        raise ValueError("unterminated regex")
    i += 1
    while i < len(src) and src[i].isalpha():  # flags
        i += 1
    return i


def check_js(src: str) -> None:
    """Raise ValueError if strings, templates, comments, regexes or brackets do not close."""
    stack, prev, i, closing = [], "", 0, {")": "(", "]": "[", "}": "{"}
    while i < len(src):
        c = src[i]
        if src.startswith("//", i):
            end = src.find("\n", i)
            i = len(src) if end < 0 else end
        elif src.startswith("/*", i):
            end = src.find("*/", i + 2)
            if end < 0:
                raise ValueError("unterminated comment")
            i = end + 2
        elif c in "'\"":
            i, prev = _skip_string(src, i, c), "a"
        elif c == "`" or (c == "}" and stack and stack[-1] == "${"):
            if c == "}":
                stack.pop()
            i = _skip_template(src, i + 1, stack)
            prev = "a" if src[i - 1] == "`" else "("  # after ${ an expression starts
        elif c == "/" and prev in REGEX_BEFORE:
            i, prev = _skip_regex(src, i), "a"
        else:
            if c in "([{":
                stack.append(c)
            elif c in ")]}":
                if not stack or stack.pop() != closing[c]:
                    raise ValueError(f"unbalanced {c!r} at {i}")
            if not c.isspace():
                prev = c if not (c.isalnum() or c in "_$") else "a"
            i += 1
    if stack:
        raise ValueError(f"unclosed {stack[-1]!r}")


@pytest.mark.parametrize("bad", ["function f() {", "const a = 'x;", "const t = `a ${b`;",
                                 "f(a));", "/* open", "const r = /ab;"])
def test_check_js_finds_breakage(bad):
    with pytest.raises(ValueError):
        check_js(bad)


def test_check_js_accepts_tricky_valid_code():
    check_js("const a = `x ${f({ b: `y ${c}` })} z`; const r = /[/}]+/g; const d = e / 2 / f;"
             " // } unmatched in a comment\n const s = '}' + \"{\";")


def test_app_js_parses():
    check_js((STATIC_DIR / "app.js").read_text(encoding="utf-8"))


def test_every_element_id_used_by_js_exists():
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    used = set(re.findall(r'\$\("([\w-]+)"\)', (STATIC_DIR / "app.js").read_text(encoding="utf-8")))
    assert used - set(re.findall(r'id="([\w-]+)"', html)) - CREATED_BY_JS == set()


def test_page_and_script_are_served(tmp_path):
    manifest = {"set_id": "s", "annotator": "A1", "codebook_version": "v1", "items": [], "reserve": []}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(App(tmp_path, manifest, {}, {}), STATIC_DIR))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/") as r:
            assert r.headers["Content-Type"] == "text/html" and b'<script src="app.js">' in r.read()
        with urllib.request.urlopen(base + "/app.js") as r:
            assert r.headers["Content-Type"] == "text/javascript" and b'"use strict"' in r.read()
    finally:
        httpd.shutdown()
        httpd.server_close()

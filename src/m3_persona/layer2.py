"""Layer 2: select reviews, build the prompt, check evidence (design.md §4.3). Pure functions.

The LLM is never trusted on evidence: every quote must be found in the review it cites,
otherwise it is dropped, and a field left without evidence becomes value=None, confidence="low".
FIELD_DEFINITIONS and RULES are the codebook (CODEBOOK_VERSION); the annotator tool shows the same text to the human annotator.
"""
import html
import json
import re
from typing import Any, Dict, List, Mapping, Optional, Tuple

CODEBOOK_VERSION = "v3"  # v2: value is a keyword list (#60); v3: confidence per topic H>=3/M=2/L=1 (#66)
FIELDS = ("preferred_features", "dislikes", "typical_use_case", "quality_priority")
FIELD_DEFINITIONS = {
    "preferred_features": "Product attributes the user praises or looks for.",
    "dislikes": "Product attributes the user complains about or avoids.",
    "typical_use_case": "What the user uses the products for, where, or for whom.",
    "quality_priority": "The quality dimension the user cares about most: "
                        "durability, comfort, performance, appearance, or value.",
}
CONFIDENCE = ("high", "medium", "low")
RULES = """Rules:
- value: short English keywords (1-4 words, lowercase, your own words, not copied sentences) separated by "; ", one per distinct topic (products may differ), e.g. "battery life; soft fabric; easy setup". Merge words that mean the same topic. For quality_priority use exactly one of: durability, comfort, performance, appearance, value. Use null when no review supports the field directly.
- Direct evidence means the user says it: what they like, dislike, use the product for, or who it is for. A star rating, the product type or a plain description is not evidence. dislikes excludes shipping and seller problems.
- preferred_features and dislikes are specific attributes (e.g. "long cable"), not general words like "quality" or "durability". quality_priority is the dimension supported by the most reviews; on a tie, the one in the most recent review.
- evidence: for every topic in value, one item from each review that supports it (one quote per review is enough), each with the review_id and a quote copied word for word from that review's title or text.
- confidence: count the distinct reviews that support each topic and rate the best-supported topic: "high" = 3 or more reviews; "medium" = 2 reviews; "low" = 1 review or only implied. Count reviews, not quotes.
- If value is null, use confidence "low" and an empty evidence list. Never guess."""
INTROS = (  # two wordings with the same meaning, for the prompt-stability check (design §4.8)
    "You build a buyer profile from a shopper's own product reviews.",
    "Read the product reviews below, all written by one shopper, and describe that shopper's preferences.",
)
MAX_TOKENS = 4000

_FIELD_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["value", "confidence", "evidence"],
    "properties": {
        "value": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "confidence": {"type": "string", "enum": list(CONFIDENCE)},
        "evidence": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["review_id", "quote"],
            "properties": {"review_id": {"type": "string"}, "quote": {"type": "string"}}}},
    },
}
SCHEMA = {"type": "object", "additionalProperties": False, "required": list(FIELDS),
          "properties": {f: _FIELD_SCHEMA for f in FIELDS}}


_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)  # 8.8% of reviews contain literal <br /> (issue #56)


def _clean(raw: str) -> str:
    """HTML entities decoded and <br> tags turned into line breaks; other text in <...> is kept."""
    return _BR.sub("\n", html.unescape(raw))


def _shown(purchase: Mapping[str, Any]) -> Dict[str, Any]:
    """The review as the LLM and the annotator see it (see _clean)."""
    return {"review_id": purchase["review_id"], "parent_asin": purchase["parent_asin"],
            "category": purchase["category"], "rating": purchase["rating"],
            "timestamp": purchase["timestamp"],
            "title": _clean(purchase["title"]), "text": _clean(purchase["text"])}


def select_reviews(purchases: List[Mapping[str, Any]], target: Mapping[str, Any],
                   max_chars: int) -> Tuple[List[Dict[str, Any]], bool]:
    """All reviews except the target's, newest first, cut to max_chars by dropping whole older reviews.

    Returns (reviews, truncated). The newest review is always kept, even if it alone is longer.
    """
    others = [p for p in purchases
              if p["review_id"] != target["review_id"] and p["parent_asin"] != target["parent_asin"]]
    others.sort(key=lambda p: (p["timestamp"], p["review_id"]), reverse=True)
    kept: List[Dict[str, Any]] = []
    used = 0
    for p in others:
        review = _shown(p)
        size = len(review["title"]) + len(review["text"])
        if kept and used + size > max_chars:
            return kept, True
        kept.append(review)
        used += size
    return kept, False


def build_prompt(reviews: List[Mapping[str, Any]], titles: Mapping[str, str],
                 variant: int = 0) -> Tuple[str, str, Dict[str, Any]]:
    """(system, user, params). `titles` maps parent_asin -> product title from M2 (may be missing)."""
    definitions = "\n".join(f"- {f}: {FIELD_DEFINITIONS[f]}" for f in FIELDS)
    system = f"{INTROS[variant]}\n\nFields:\n{definitions}\n\n{RULES}"
    blocks = [f"[review_id: {r['review_id']}] category: {r['category']} | "
              f"product: {titles.get(r['parent_asin'], 'unknown')} | rating: {r['rating']:g}/5\n"
              f"Title: {r['title']}\nText: {r['text']}" for r in reviews]
    user = "Reviews (newest first):\n\n" + "\n\n".join(blocks)
    return system, user, {"schema": SCHEMA, "max_tokens": MAX_TOKENS}


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _quote_found(quote: str, review: Mapping[str, Any]) -> bool:
    q = _norm(quote)
    return bool(q) and (q in _norm(review["title"]) or q in _norm(review["text"]))


def parse_layer2(text: str, reviews: List[Mapping[str, Any]]) -> Tuple[Dict[str, Any], Dict[str, int]]:
    """LLM JSON -> (layer2 fields, stats). Raises ValueError on JSON or structure errors."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Layer 2 output is not valid JSON: {e}") from e
    by_id = {r["review_id"]: r for r in reviews}
    stats = {"quotes_total": 0, "quotes_invalid": 0, "fields_null": 0, "fields_nulled_no_evidence": 0}
    layer2: Dict[str, Any] = {}
    for field in FIELDS:
        raw = data.get(field) if isinstance(data, dict) else None
        if not isinstance(raw, dict) or raw.get("confidence") not in CONFIDENCE \
                or not isinstance(raw.get("evidence"), list):
            raise ValueError(f"Layer 2 field {field!r} is missing or malformed")
        value: Optional[str] = raw.get("value")
        value = value.strip() if isinstance(value, str) and value.strip() else None
        evidence, seen = [], set()
        for item in raw["evidence"]:
            stats["quotes_total"] += 1
            rid, quote = item.get("review_id"), item.get("quote")
            if not isinstance(quote, str) or rid not in by_id or not _quote_found(quote, by_id[rid]):
                stats["quotes_invalid"] += 1
                continue
            if (rid, _norm(quote)) not in seen:
                seen.add((rid, _norm(quote)))
                evidence.append({"review_id": rid, "quote": quote.strip()})
        if value is not None and not evidence:
            stats["fields_nulled_no_evidence"] += 1
            value = None
        if value is None:
            stats["fields_null"] += 1
            layer2[field] = {"value": None, "confidence": "low", "evidence": []}
        else:
            layer2[field] = {"value": value, "confidence": raw["confidence"], "evidence": evidence}
    return layer2, stats

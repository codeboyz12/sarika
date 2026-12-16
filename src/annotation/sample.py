"""Choose the pilot, gold and repeat users and build manifest.json (annotator design §5).

Only train users are used. Strata = target category x review-length tertile (9 cells),
with equal allocation so every cell is covered. The reviews shown to the annotator come from
M3's own select_reviews, so the annotator and the LLM read exactly the same input.
M3 T11 imports pilot_sample() to run the pilot on the same 100 users.
"""
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from src.common.config import RunConfig, get_git_commit, load_config
from src.common.io_utils import read_json, write_json
from src.common.seed import make_rng
from src.m3_persona.layer2 import CODEBOOK_VERSION, select_reviews
from src.m3_persona.target import choose_target, price_index

Candidate = Dict[str, Any]


def candidates(users: List[Mapping[str, Any]], prices: Mapping[str, bool],
               max_chars: int) -> List[Candidate]:
    """Users that have a target, with what the annotator will see. Sorted by user_id."""
    out = []
    for user in sorted(users, key=lambda u: u["user_id"]):
        target = choose_target(user["purchases"], prices)
        if target is None:
            continue
        reviews, truncated = select_reviews(user["purchases"], target, max_chars)
        out.append({"user_id": user["user_id"], "target_review_id": target["review_id"],
                    "target_asin": target["parent_asin"], "category": target["category"],
                    "review_ids_shown": [r["review_id"] for r in reviews], "truncated": truncated,
                    "chars": sum(len(r["title"]) + len(r["text"]) for r in reviews)})
    return out


def add_strata(cands: List[Candidate]) -> List[Candidate]:
    """Tag each candidate with (category, length tertile); tertile cut points come from all candidates."""
    lengths = sorted(c["chars"] for c in cands)
    cut1, cut2 = lengths[len(lengths) // 3], lengths[2 * len(lengths) // 3]
    for c in cands:
        tertile = "short" if c["chars"] < cut1 else ("medium" if c["chars"] < cut2 else "long")
        c["stratum"] = f"{c['category']}|{tertile}"
    return cands


def _stratified(pool: List[Candidate], n: int, seed: int, namespace: str) -> List[Candidate]:
    """Equal allocation over strata (sorted); leftover slots go to the first strata. Order-independent."""
    groups: Dict[str, List[Candidate]] = {}
    for c in sorted(pool, key=lambda c: c["user_id"]):
        groups.setdefault(c["stratum"], []).append(c)
    names = sorted(groups)
    base, extra = divmod(n, len(names))
    chosen = []
    for i, name in enumerate(names):
        want = base + (1 if i < extra else 0)
        if want > len(groups[name]):
            raise ValueError(f"stratum {name} has {len(groups[name])} users, needs {want}")
        chosen += make_rng(seed, f"{namespace}|{name}").sample(groups[name], want)
    return sorted(chosen, key=lambda c: c["user_id"])


def pilot_sample(cands: List[Candidate], seed: int, n: int) -> List[Candidate]:
    return _stratified(cands, n, seed, "annotation.pilot")


def gold_order(pilot: List[Candidate], seed: int, n_gold: int, n_repeat: int, repeat_after: int,
               draw: int = 1, exclude: Sequence[str] = ()) -> Tuple[List[Candidate], List[Candidate], List[Candidate]]:
    """(gold in annotation order, repeats, reserve).

    Repeats are drawn from the first `repeat_after` gold items and put after the last gold item,
    so at least (n_gold - repeat_after) other users come between an item and its repeat.
    Reserve = the other pilot users, in random order, to replace skipped users.
    A new `draw` gives a new gold sample from the same pilot; `exclude` (users the annotator has
    already read) are left out of both gold and reserve. Draw 1 reproduces the original sample.
    """
    tag = "" if draw == 1 else f".draw{draw}"
    pool = [c for c in pilot if c["user_id"] not in set(exclude)]
    gold = _stratified(pool, n_gold, seed, "annotation.gold" + tag)
    make_rng(seed, "annotation.order" + tag).shuffle(gold)
    repeats = make_rng(seed, "annotation.repeat" + tag).sample(gold[:repeat_after], n_repeat)
    in_gold = {c["user_id"] for c in gold}
    reserve = [c for c in pool if c["user_id"] not in in_gold]
    make_rng(seed, "annotation.reserve" + tag).shuffle(reserve)
    return gold, repeats, reserve


def _item(c: Candidate, index: int, repeat_of: Optional[str]) -> Dict[str, Any]:
    keys = ("user_id", "target_review_id", "target_asin", "category", "stratum",
            "review_ids_shown", "truncated")
    return {"index": index, "repeat_of": repeat_of, **{k: c[k] for k in keys}}


def build_manifest(ann: Mapping[str, Any], seed: int, max_chars: int, git_commit: str,
                   gold: List[Candidate], repeats: List[Candidate],
                   reserve: List[Candidate]) -> Dict[str, Any]:
    items = [_item(c, i, None) for i, c in enumerate(gold)]
    items += [_item(c, len(gold) + i, c["user_id"]) for i, c in enumerate(repeats)]
    return {"set_id": ann["set_id"], "split": "train", "seed": seed, "max_review_chars": max_chars,
            "codebook_version": CODEBOOK_VERSION, "annotator": ann["annotator"],
            "m1_version": ann["m1_version"], "m2_version": ann["m2_version"], "git_commit": git_commit,
            "draw": ann.get("draw", 1), "excluded_users": list(ann.get("exclude_users", [])),
            "items": items, "reserve": [_item(c, -1, None) for c in reserve]}


def make_manifest(config: RunConfig) -> Dict[str, Any]:
    ann, m3 = config.module("ANNOTATION"), config.module("M3")
    if ann["codebook_version"] != CODEBOOK_VERSION:
        raise ValueError(f"config codebook {ann['codebook_version']} != code {CODEBOOK_VERSION}")
    out = config.path("outputs")
    users = read_json(out / "m1" / f"v{ann['m1_version']}" / "users_train.json")  # train only
    prices = price_index(read_json(out / "m2" / f"v{ann['m2_version']}" / "fact_sheet_index.json"))
    cands = add_strata(candidates(users, prices, m3["max_review_chars"]))
    pilot = pilot_sample(cands, config.seed, ann["n_pilot"])
    gold, repeats, reserve = gold_order(pilot, config.seed, ann["n_gold"], ann["n_repeat"], ann["repeat_after"],
                                        ann.get("draw", 1), ann.get("exclude_users", []))
    return build_manifest(ann, config.seed, m3["max_review_chars"], get_git_commit(),
                          gold, repeats, reserve)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Create manifest.json for an annotation set")
    parser.add_argument("--config", type=Path, required=True)
    config = load_config(parser.parse_args(argv).config)
    path = config.path("outputs") / "annotation" / config.module("ANNOTATION")["set_id"] / "manifest.json"
    if path.exists():
        print(f"{path} already exists, not overwriting", file=sys.stderr)
        return 0
    manifest = make_manifest(config)
    write_json(path, manifest)
    print(f"wrote {path}: {len(manifest['items'])} items, {len(manifest['reserve'])} reserve")
    return 0


if __name__ == "__main__":
    sys.exit(main())

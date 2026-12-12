import os
import subprocess
import sys

from src.common.seed import derive_seed, make_rng


def _draws(rng, n=20):
    return [rng.random() for _ in range(n)]


def test_same_seed_and_namespace_give_same_sequence():
    assert _draws(make_rng(42, "m1.split")) == _draws(make_rng(42, "m1.split"))


def test_different_namespace_gives_different_sequence():
    assert _draws(make_rng(42, "m1.split")) != _draws(make_rng(42, "m1.sample.Electronics"))


def test_different_seed_gives_different_sequence():
    assert _draws(make_rng(42, "m1.split")) != _draws(make_rng(43, "m1.split"))


def test_rngs_are_independent():
    # Drawing from one RNG must not change another RNG's sequence.
    expected = _draws(make_rng(42, "b"))
    a, b = make_rng(42, "a"), make_rng(42, "b")
    _draws(a, 100)
    assert _draws(b) == expected


def test_pinned_values_guard_against_algorithm_change():
    # If these fail, the derivation changed and every previous split/sample
    # would no longer be reproducible. Only update them together with a new
    # module version (see CLAUDE.md, experiment versioning).
    assert derive_seed(42, "m1.split") == 8817215001873726678
    assert make_rng(42, "m1.split").random() == 0.8243817109742744


def test_stable_across_processes_with_different_hash_seed():
    code = "from src.common.seed import make_rng; print(repr(make_rng(42, 'm1.split').random()))"
    outputs = set()
    for hash_seed in ("0", "123"):
        env = dict(os.environ, PYTHONHASHSEED=hash_seed)
        result = subprocess.run(
            [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True
        )
        outputs.add(result.stdout.strip())
    assert outputs == {"0.8243817109742744"}

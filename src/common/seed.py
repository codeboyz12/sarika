"""Deterministic random number generators (architecture.md §6: seed management).

Every random step gets its own RNG, derived from the run seed plus a namespace
string (e.g. "m1.split", "m1.sample.Electronics"). This means:
- the same seed + namespace always gives the same sequence, on any machine;
- adding a new random step elsewhere never shifts the numbers of existing steps.

Do not use the global `random` module or Python's built-in hash(): hash() of a
string changes between processes (PYTHONHASHSEED), so results would not repeat.
"""
import hashlib
import random


def derive_seed(seed: int, namespace: str) -> int:
    """Combine the run seed and a namespace into a 64-bit integer seed via SHA-256."""
    digest = hashlib.sha256(f"{seed}|{namespace}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def make_rng(seed: int, namespace: str) -> random.Random:
    """Return an independent random.Random for one random step."""
    return random.Random(derive_seed(seed, namespace))

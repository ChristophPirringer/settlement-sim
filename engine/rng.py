"""Seeded random numbers, so the same seed always gives the same settlement.

Rule for the whole project: never use the global `random` module in the
engine. Always take a stream from make_rng().
"""
import hashlib
import json
import random


def make_rng(seed, *parts):
    """Return an independent random stream for one generation step.

    seed:  the settlement's seed.
    parts: labels naming the step, e.g. ("temples",) or ("person", 17).
    The same seed and parts always give the same stream.
    """
    # json.dumps keeps the parts unambiguous: ("a:b",) and ("a", "b")
    # become different texts, as do 1 and "1".
    text = json.dumps([seed, *parts])

    # hashlib gives the same result on every run and every machine.
    # Python's built-in hash() does NOT: it is randomized per run for
    # text, so it must never be used for seeding.
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def weighted_choice(rng, weights):
    """Pick one key of `weights` (a dict of item -> weight) at random.

    An item with weight 0 (or less) is never picked. Raises ValueError if
    nothing can be picked, e.g. every candidate was ruled out by a gate.
    """
    # Sorting makes the result independent of the order in which the
    # caller built the dict, which keeps seeds reproducible.
    candidates = sorted(
        ((item, w) for item, w in weights.items() if w > 0),
        key=lambda pair: str(pair[0]),
    )
    if not candidates:
        raise ValueError("No candidate has a weight above zero.")

    total = sum(w for _, w in candidates)
    roll = rng.random() * total  # a point somewhere on the combined length
    running = 0.0
    for item, w in candidates:
        running += w
        if roll < running:
            return item
    return candidates[-1][0]  # guard against floating-point rounding
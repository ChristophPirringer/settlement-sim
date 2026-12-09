"""Exact counts that still vary with the seed. Pure Python, no Django."""
from .apportion import apportion
from .rng import make_rng


def seeded_quotas(seed, parts, expected, total):
    """Whole numbers close to the expected counts, adding up to `total`.

    The whole part of each expected count is guaranteed. The fraction becomes
    a seeded chance of one more: an expected 0.3 appears as 1 in about 30% of
    seeds. Any difference to `total` is absorbed by the key with the largest
    expected count.

    parts:    labels for the random streams, e.g. ("classes",).
    expected: dict of key -> expected count (0 or more); the values should add
              up to `total`.
    """
    counts = {}
    for key in sorted(expected, key=str):  # sorted: independent of dict order
        value = expected[key]
        whole = int(value)
        roll = make_rng(seed, *parts, str(key)).random()
        counts[key] = whole + (1 if roll < value - whole else 0)

    difference = total - sum(counts.values())
    if difference:
        largest = min(counts, key=lambda key: (-expected[key], str(key)))
        counts[largest] += difference
        if counts[largest] < 0:
            # Only possible in tiny populations with many rare candidates.
            return apportion(total, expected)
    return counts
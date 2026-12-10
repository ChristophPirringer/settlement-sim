"""Seeded random variation of weights. Pure Python, no Django.

Two settlements with the same inputs but different seeds should not have
exactly the same mix of races, classes and faiths. Every candidate's weight is
multiplied by a random factor from its own sub-seed. The factor is log-normal:
always above 0, and as likely to be 20% too high as 20% too low.

PROVISIONAL numbers (my assumptions): change the spreads below.
"""
import math

from .rng import make_rng

# The spread (standard deviation of the logarithm) of the variation.
# 0.25 means a typical factor between about 0.8 and 1.3.
NOISE = {
    "races": 0.25,
    "faiths": 0.30,
    "classes": 0.15,
    "level_ratio": 0.10,
    "age_groups": 0.10,
    "dominant_share": 0.25,
    "dominant_split": 0.30,
}


def jitter(seed, label, key, spread):
    """The random factor for one candidate. Repeatable for the same arguments."""
    if spread < 0:
        raise ValueError("The spread must not be negative.")
    if spread == 0:
        return 1.0
    # Each candidate has its own stream, so adding a candidate never changes
    # the factor of another one.
    return math.exp(make_rng(seed, "noise", label, str(key)).gauss(0, spread))


def jitter_weights(seed, label, weights, spread, skip=(), keep_total=False):
    """Multiply every weight by its random factor.

    skip:       keys that keep their weight exactly.
    keep_total: rescale the changed weights so that their total stays what it
                was, which moves them only against each other.
    A weight of 0 stays 0.
    """
    result = {
        key: weight if key in skip else weight * jitter(seed, label, key, spread)
        for key, weight in weights.items()
    }
    if keep_total:
        changed = [key for key in weights if key not in skip]
        before = sum(weights[key] for key in changed)
        after = sum(result[key] for key in changed)
        if after > 0:
            scale = before / after
            for key in changed:
                result[key] *= scale
    return result
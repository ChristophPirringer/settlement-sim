"""Which faiths are established in a settlement, and their followers.

Pure Python, no Django.

PROVISIONAL rule (my assumption): a settlement has only a handful of
organized faiths, and their number grows slowly with the number of
followers. Everyone follows one of them.
"""
import math

from .apportion import apportion_at_least_one
from .rng import make_rng, weighted_choice

# The most faiths any settlement has, however large.
MAX_FAITHS = 12


def established_count(followers):
    """How many organized faiths a settlement with this many followers has.

    Roughly 1 for a hamlet, 4 for 100 followers, 7 for 1,000, 10 for 10,000.
    """
    if followers < 1:
        return 0
    return max(1, min(MAX_FAITHS, round(3 * math.log10(followers) - 2)))


def choose_established(seed, label, weights, count):
    """Pick `count` different candidates by seeded weighted draws.

    Heavier candidates are more likely to be picked. Candidates with a weight
    of zero (or less) are never picked. If fewer than `count` candidates can
    be picked, all of them are returned.
    """
    remaining = {key: w for key, w in weights.items() if w > 0}
    rng = make_rng(seed, label, "established")

    chosen = []
    while remaining and len(chosen) < count:
        pick = weighted_choice(rng, remaining)
        chosen.append(pick)
        del remaining[pick]  # no candidate can be drawn twice
    return chosen


def distribute_faiths(seed, label, followers, weights):
    """Split `followers` people between the settlement's established faiths.

    Returns a dict with every key of `weights`: the established faiths get at
    least one follower each, all others get 0, and the counts add up to
    `followers`.
    """
    result = {key: 0 for key in weights}
    if followers < 1:
        return result

    count = min(established_count(followers), followers)
    established = choose_established(seed, label, weights, count)
    if not established:
        raise ValueError("No candidate has a weight above zero.")

    result.update(apportion_at_least_one(followers, {key: weights[key] for key in established}))
    return result
"""Which races, deities (or anything else) exist at all in a settlement.

A candidate whose theoretical share is under RARE_SHARE may not exist:
a seeded roll decides, and the chance depends on how many members it
would have. Pure Python, no Django.

PROVISIONAL numbers (my assumptions): change them here.
"""
from .apportion import apportion_at_least_one
from .rng import make_rng

# Candidates with at least this share are always present (the "sub 5% is rare" rule).
RARE_SHARE = 0.05

# A rare candidate with this many expected members is certain to exist.
# Below that, the chance is expected members / VIABLE_COUNT.
VIABLE_COUNT = 20

# Floating-point noise: a share that should be exactly 5% can come out as
# 0.04999999999999999. Without this tolerance it would count as rare.
_EPSILON = 1e-9


def presence_probability(share, population):
    """Chance that a candidate with this share exists in this population."""
    if share <= 0:
        return 0.0
    if share >= RARE_SHARE - _EPSILON:
        return 1.0
    return min(1.0, share * population / VIABLE_COUNT)


def choose_present(seed, label, weights, population, always=(), max_present=None):
    """Decide which candidates exist. Returns {key: weight} for the present ones.

    seed, label: the settlement seed and the name of this step ("races").
                 Each candidate rolls with make_rng(seed, label, key), so one
                 candidate's roll never changes another's.
    weights:     dict of key -> weight. Weight 0 or less never exists.
    population:  how many people the candidates divide between.
    always:      keys that are present whatever the roll says.
    max_present: at most this many survive (the heaviest are kept).
    """
    positive = {key: w for key, w in weights.items() if w > 0}
    if not positive:
        return {}

    total = sum(positive.values())
    present = {}
    for key in sorted(positive, key=str):  # sorted: independent of dict order
        share = positive[key] / total
        roll = make_rng(seed, label, str(key)).random()
        if key in always or roll < presence_probability(share, population):
            present[key] = positive[key]

    # Something must always exist: if every roll failed, the heaviest candidate wins.
    if not present:
        heaviest = min(positive, key=lambda key: (-positive[key], str(key)))
        present[heaviest] = positive[heaviest]

    # Never more candidates than people. The heaviest are kept; the key breaks ties.
    if max_present is not None and len(present) > max_present:
        kept = sorted(present, key=lambda key: (-present[key], str(key)))[:max_present]
        present = {key: present[key] for key in kept}

    return present


def distribute(seed, label, total, weights, always=()):
    """Split `total` people between candidates; absent candidates get 0.

    Returns a dict with every key of `weights`. The counts add up to `total`,
    and every candidate that exists has at least one member.
    """
    result = {key: 0 for key in weights}
    if total == 0:
        return result

    present = choose_present(seed, label, weights, total, always, max_present=total)
    if not present:
        raise ValueError("No candidate has a weight above zero.")

    result.update(apportion_at_least_one(total, present))
    return result
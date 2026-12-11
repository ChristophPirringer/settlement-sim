"""How many businesses of each kind a settlement supports. Pure Python, no Django.

Based on "Medieval Demographics Made Easy" by S. John Ross: each kind of
business has a support value (SV), and a settlement has one such business
per SV inhabitants.
"""
from .rng import make_rng


def sv_factor(seed, slug):
    """Per-settlement variation of one support value.

    The PDF adjusts each SV by (4d4 - 6) x 10 percent, so the factor runs
    from 0.8 (a roll of 4) to 2.0 (a roll of 16). A bigger factor means a
    bigger SV, which means fewer businesses.
    """
    rng = make_rng(seed, "sv", slug)
    roll = sum(rng.randint(1, 4) for _ in range(4))
    return 1 + (roll - 6) / 10


def expected_count(population, support_value, factor, multiplier):
    """The exact, usually fractional, number of businesses: population / SV."""
    if support_value <= 0 or factor <= 0:
        raise ValueError("Support value and factor must be greater than zero.")
    return population * multiplier / (support_value * factor)


def business_count(seed, slug, population, support_value, multiplier, basic_from=None):
    """Whole number of businesses of one kind.

    multiplier: the combined weight rules (0 means ruled out completely).
    basic_from: for a settlement basic, the population from which there is
                always at least one (None: no guarantee). A multiplier of 0
                still means none: a basic that needs water is never guaranteed
                in a dry settlement.
    The whole part is guaranteed; the fraction is a chance of one more,
    decided by a seeded roll, so the same seed always gives the same answer.
    """
    if multiplier <= 0:
        return 0

    expected = expected_count(population, support_value, sv_factor(seed, slug), multiplier)
    whole = int(expected)
    roll = make_rng(seed, "business", slug).random()
    count = whole + (1 if roll < expected - whole else 0)
    if basic_from is not None and population >= basic_from:
        count = max(count, 1)
    return count
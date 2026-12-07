"""How strongly a deity's popularity follows the races of a settlement.

Pure Python, no Django.

PROVISIONAL numbers (my assumptions): change them here.
"""

# A deity tied to races that make up none of the settlement still keeps
# this fraction of its weight (some individuals worship the god anyway).
AFFINITY_FLOOR = 0.05

# When the tied races make up this share of the population (or more), the
# deity has its full weight. Below that the weight falls in a straight line.
AFFINITY_SATURATION = 0.25


def affinity_multiplier(affinity, race_shares):
    """Factor between AFFINITY_FLOOR and 1 for a deity in a settlement.

    affinity:    race slugs the deity is tied to; empty means a universal deity.
    race_shares: dict of race slug -> share of the population (0 to 1), or
                 None if the settlement's races are not known (then the
                 affinity is ignored).
    Slugs that do not appear in race_shares, including races that do not
    exist in the database at all, count as absent.
    """
    if not affinity or race_shares is None:
        return 1.0

    share = sum(race_shares.get(slug, 0.0) for slug in affinity)
    fraction = min(1.0, share / AFFINITY_SATURATION)
    return AFFINITY_FLOOR + (1 - AFFINITY_FLOOR) * fraction
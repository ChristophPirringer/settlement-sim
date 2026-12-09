"""How strongly a deity's popularity follows the races of a settlement.

Pure Python, no Django.

PROVISIONAL numbers (my assumptions): change them here.

The multiplier is a curve over the combined share of the deity's tied races:
  - none of them live here: AFFINITY_FLOOR (5% of the weight),
  - AFFINITY_SATURATION (25%) of the population: the normal weight (x1),
  - AFFINITY_PEAK_SHARE (75%) or more: AFFINITY_PEAK times the weight (x3).
Between those points the curve is a straight line.
"""

# A deity tied to races that make up none of the settlement still keeps
# this fraction of its weight (some individuals worship the god anyway).
AFFINITY_FLOOR = 0.05

# When the tied races make up this share of the population, the deity has its
# normal weight. Below that the weight falls in a straight line to the floor.
AFFINITY_SATURATION = 0.25

# Above the saturation point the weight keeps rising, up to this multiple of
# the normal weight, reached when the tied races make up this share.
AFFINITY_PEAK_SHARE = 0.75
AFFINITY_PEAK = 3.0


def affinity_multiplier(affinity, race_shares):
    """Factor between AFFINITY_FLOOR and AFFINITY_PEAK for a deity in a settlement.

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

    if share <= AFFINITY_SATURATION:
        fraction = share / AFFINITY_SATURATION
        return AFFINITY_FLOOR + (1 - AFFINITY_FLOOR) * fraction

    fraction = min(1.0, (share - AFFINITY_SATURATION) / (AFFINITY_PEAK_SHARE - AFFINITY_SATURATION))
    return 1.0 + (AFFINITY_PEAK - 1.0) * fraction
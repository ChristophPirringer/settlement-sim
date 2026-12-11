"""Population arithmetic and size categories. Pure Python, no Django.

The formulas from "Medieval Demographics Made Easy" will be added here.
"""

# DMG community size categories as (largest population in the category, name),
# from the 3.5 DMG table: thorp 20-80, hamlet 81-400, village 401-900, small
# town 901-2,000, large town 2,001-5,000, small city 5,001-12,000, large city
# 12,001-25,000, metropolis above. Settlements below 20 count as thorps.
COMMUNITY_SIZES = [
    (80, "Thorp"),
    (400, "Hamlet"),
    (900, "Village"),
    (2_000, "Small town"),
    (5_000, "Large town"),
    (12_000, "Small city"),
    (25_000, "Large city"),
]

# Everything above the last limit above.
LARGEST_COMMUNITY = "Metropolis"


# All category names, smallest first.
COMMUNITY_SIZE_NAMES = [name for _, name in COMMUNITY_SIZES] + [LARGEST_COMMUNITY]


def size_minimum(name):
    """The smallest population of a community size category (1 for the smallest)."""
    if name not in COMMUNITY_SIZE_NAMES:
        raise ValueError(f"Unknown community size: {name!r}")
    position = COMMUNITY_SIZE_NAMES.index(name)
    return 1 if position == 0 else COMMUNITY_SIZES[position - 1][0] + 1


def community_size(population):
    """Name of the community size category for a population."""
    if population < 1:
        raise ValueError("Population must be at least 1.")
    for limit, name in COMMUNITY_SIZES:
        if population <= limit:
            return name
    return LARGEST_COMMUNITY

# PROVISIONAL RULE (my own assumption, not from the DMG): the share of
# inhabitants who follow a deity rises linearly from 20% at religiosity 0
# to 100% at religiosity 100 (60% at the neutral 50). Change it here.
DEVOUT_AT_ZERO = 0.2


def devout_population(population, religiosity):
    """How many inhabitants follow a deity, given the religiosity slider (0 to 100)."""
    if not 0 <= religiosity <= 100:
        raise ValueError("Religiosity must be between 0 and 100.")
    share = DEVOUT_AT_ZERO + (1 - DEVOUT_AT_ZERO) * religiosity / 100
    return round(population * share)
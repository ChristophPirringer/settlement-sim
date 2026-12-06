"""Population arithmetic and size categories. Pure Python, no Django.

The formulas from "Medieval Demographics Made Easy" will be added here.
"""

# DMG community size categories as (largest population in the category, name).
# I wrote these from memory: please check them against the DMG.
COMMUNITY_SIZES = [
    (20, "Thorp"),
    (60, "Hamlet"),
    (200, "Village"),
    (2_000, "Small town"),
    (5_000, "Large town"),
    (12_000, "Small city"),
    (25_000, "Large city"),
]

# Everything above the last limit above.
LARGEST_COMMUNITY = "Metropolis"


def community_size(population):
    """Name of the community size category for a population."""
    if population < 1:
        raise ValueError("Population must be at least 1.")
    for limit, name in COMMUNITY_SIZES:
        if population <= limit:
            return name
    return LARGEST_COMMUNITY
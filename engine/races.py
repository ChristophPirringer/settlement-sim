"""How a settlement's inhabitants divide between races. Pure Python, no Django.

PROVISIONAL RULES (my assumptions, loosely based on the DMG's racial-mix
profiles: integrated, mixed and isolated). Check the numbers against your
copy of the DMG and change them here.
"""

# (homogeneity slider value, combined share of the dominant race or races).
# The curve is a straight line between neighbouring points.
DOMINANT_SHARE_ANCHORS = [(0, 0.37), (50, 0.79), (100, 0.98)]


def dominant_share(homogeneity):
    """Combined share (0 to 1) of the dominant race(s) at a homogeneity value."""
    if not 0 <= homogeneity <= 100:
        raise ValueError("Homogeneity must be between 0 and 100.")

    # Find the line segment that contains the value and walk along it.
    for (x0, y0), (x1, y1) in zip(DOMINANT_SHARE_ANCHORS, DOMINANT_SHARE_ANCHORS[1:]):
        if homogeneity <= x1:
            return y0 + (y1 - y0) * (homogeneity - x0) / (x1 - x0)


def race_weights(homogeneity, dominant, base_weights):
    """Relative weight of every race in a settlement; the weights add up to 1.

    homogeneity:  the slider value, 0 to 100
    dominant:     slugs of the dominant race(s)
    base_weights: dict of slug -> how common the race is as a minority.
                  It must contain every dominant race.
    """
    dominant = sorted(set(dominant))  # no duplicates, stable order
    if not dominant:
        raise ValueError("At least one dominant race is required.")
    unknown = set(dominant) - set(base_weights)
    if unknown:
        raise ValueError(f"Unknown dominant race(s): {sorted(unknown)}")

    # Minorities: every race that is not dominant and can occur at all.
    minorities = {
        slug: weight for slug, weight in base_weights.items()
        if slug not in dominant and weight > 0
    }
    # With nobody else to share with, the dominant race(s) take everything.
    share = dominant_share(homogeneity) if minorities else 1.0

    result = {slug: 0.0 for slug in base_weights}
    for slug in dominant:
        result[slug] = share / len(dominant)

    minority_total = sum(minorities.values())
    for slug, weight in minorities.items():
        result[slug] = (1 - share) * weight / minority_total
    return result
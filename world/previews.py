"""Calculations shared by the settlement detail page and the generator."""
from engine.businesses import business_count
from engine.presence import distribute
from engine.races import race_weights
from rules.models import BusinessType
from rules.weighting import business_multipliers, race_base_weights


def race_counts(settlement):
    """How many inhabitants of each race the settlement has.

    Returns (counts, dominant_slugs). counts is a dict of race slug -> number,
    adding up to the population; it is empty if no dominant race is chosen.
    """
    dominant_slugs = [race.slug for race in settlement.dominant_races.filter(is_active=True)]
    if not dominant_slugs:
        return {}, []

    weights = race_weights(
        settlement.effective_parameters["homogeneity"], dominant_slugs, race_base_weights()
    )
    counts = distribute(
        settlement.seed, "races", settlement.population, weights, always=dominant_slugs
    )
    return counts, dominant_slugs


def business_rows(settlement):
    """How many businesses of each kind the settlement supports.

    Returns (rows, ruled_out): rows are sorted by count, biggest first, and
    leave out kinds with a count of zero; ruled_out is the number of kinds
    that a requires/forbids rule excludes entirely.
    """
    multipliers = business_multipliers(settlement.effective_parameters, settlement.tag_set)

    rows = []
    for business in BusinessType.objects.filter(is_active=True):
        count = business_count(
            settlement.seed,
            business.slug,
            settlement.population,
            business.support_value,
            multipliers[business.slug],
        )
        if count:
            rows.append({"slug": business.slug, "name": business.name, "count": count})

    rows.sort(key=lambda row: (-row["count"], row["name"]))
    ruled_out = sum(1 for multiplier in multipliers.values() if multiplier == 0)
    return rows, ruled_out
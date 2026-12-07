"""Preview calculations for the settlement detail page."""
from engine.businesses import business_count
from rules.models import BusinessType
from rules.weighting import business_multipliers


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
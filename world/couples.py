"""Statistics about the couples of a settlement."""
from engine.marriage import life_position


def _position(person):
    """The person's place in their race's adult life, in human-equivalent years."""
    race = person.race
    return life_position(person.age, race.adulthood_age, race.venerable_age)


def couple_stats(settlement):
    """Numbers about the couples, or None if there are none.

    Every couple is one husband and one wife, so counting the husbands counts
    each couple once. A positive age difference means the husband is older.
    """
    husbands = settlement.people.filter(sex="male", spouse__isnull=False).select_related(
        "race", "spouse__race"
    )

    gaps = []
    mixed = 0
    for husband in husbands:
        wife = husband.spouse
        gaps.append(_position(husband) - _position(wife))
        if husband.race_id != wife.race_id:
            mixed += 1

    if not gaps:
        return None
    return {
        "couples": len(gaps),
        "mixed": mixed,
        "mean_gap": sum(gaps) / len(gaps),
        "within_five": sum(1 for gap in gaps if abs(gap) <= 5) / len(gaps) * 100,
    }
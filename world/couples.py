"""Statistics about the couples of a settlement."""
from engine.marriage import COURTING, MARRIED, life_position, may_have_children


def _position(person):
    """The person's place in their race's adult life, in human-equivalent years."""
    race = person.race
    return life_position(person.age, race.adulthood_age, race.venerable_age)


def couple_stats(settlement):
    """Numbers about the couples (married and courting), or None if there are none.

    Every couple is counted once, from the partner with the lower index. The
    average age difference covers mixed-sex couples only; a positive value
    means the man is older.
    """
    # A widowed person's partner is their late spouse: not a couple here.
    # Someone imported without their partner is married but has no partner
    # here: not counted either.
    people = settlement.people.filter(marital_status__in=(MARRIED, COURTING),
                                      partner__isnull=False).select_related(
        "race", "partner__race"
    )

    couples = 0
    counts = {MARRIED: 0, COURTING: 0}
    same_sex = mixed = with_children = within_five = 0
    gaps = []
    for person in people:
        partner = person.partner
        if person.index > partner.index:
            continue
        couples += 1
        counts[person.marital_status] = counts.get(person.marital_status, 0) + 1
        if person.race_id != partner.race_id:
            mixed += 1
        if may_have_children(person.marital_status, person.sex, partner.sex):
            with_children += 1
        gap = _position(person) - _position(partner)
        if abs(gap) <= 5:
            within_five += 1
        if person.sex == partner.sex:
            same_sex += 1
        else:
            gaps.append(gap if person.sex == "male" else -gap)

    if not couples:
        return None
    return {
        "couples": couples,
        "married": counts[MARRIED],
        "courting": counts[COURTING],
        "same_sex": same_sex,
        "with_children": with_children,
        "mixed": mixed,
        "mean_gap": sum(gaps) / len(gaps) if gaps else None,
        "within_five": within_five / couples * 100,
    }

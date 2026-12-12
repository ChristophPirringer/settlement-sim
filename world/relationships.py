"""Relationships between inhabitants, stored (engine/relationships.py).

A person's relationships are made once (Person.related): for the notable
people when the settlement is generated, for everyone else the first time
their page or sheet is opened (ensure_relationships, from world/sheet.py
prepare). They follow only from stored facts, so they are the same whenever
they are made. Kept apart from the details (world/details.py): the tests
make everyone's details at once, but relationships only for the notable.
"""
from engine.relationships import Society, view

from .models import AgeGroup, Business, Person, Presence, Relationship


def society(settlement):
    """The settlement's people as engine/relationships.Society needs them."""
    owns = {}
    for business_id, owner_id in Business.objects.filter(settlement=settlement).values_list("id", "owner_id"):
        if owner_id is not None:
            owns.setdefault(owner_id, []).append(business_id)
    rows = list(Person.records.filter(settlement=settlement).values_list(
        "id", "index", "presence", "age_group", "alignment", "personality__code", "workplace_id",
        "mother_id", "father_id", "partner_id", "character_class__slug", "level", "class_levels"))
    index_of = {row[0]: row[1] for row in rows}
    people = {}
    for (pk, index, presence, group, alignment, personality, workplace, mother, father, partner,
         class_slug, level, class_levels) in rows:
        classes = {}
        for step in class_levels or ([{"class": class_slug, "levels": level}] if class_slug else []):
            classes[step["class"]] = classes.get(step["class"], 0) + step["levels"]
        people[index] = {
            "adult": presence == Presence.RESIDENT and group != AgeGroup.CHILD,
            "alignment": alignment, "personality": personality, "workplace": workplace,
            "owns": owns.get(pk, []), "classes": classes,
            "mother": index_of.get(mother), "father": index_of.get(father), "partner": index_of.get(partner),
        }
    return Society(settlement.seed, people)


def ensure_relationships(person, found=None):
    """Make a living adult inhabitant's relationships if they have none yet.
    Returns True if it made them."""
    if person.related or not person.is_resident or person.age_group == AgeGroup.CHILD:
        return False
    make_relationships([person], found or society(person.settlement))
    return True


def make_relationships(people, found):
    """Store the relationships of the given people (Person objects of one
    settlement), replacing any they had, and mark them made. found: a Society."""
    if not people:
        return
    Person.records.filter(pk__in=[p.pk for p in people]).update(related=True)
    for person in people:
        person.related = True
    by_index = {p.index: p for p in Person.records.filter(
        settlement_id=people[0].settlement_id).only("id", "index")}
    Relationship.objects.filter(person__in=people).delete()
    Relationship.objects.bulk_create([
        Relationship(person=person, other=by_index[other], category=category, source=source)
        for person in people
        for other, category, source in found.relationships(person.index)
        if other in by_index
    ], batch_size=2000)


def relationship_rows(person):
    """The person's relationships for the person page: each with how the other
    sees them in turn ("their_view": a category or None)."""
    rows = list(person.relationships.select_related("other__character_class", "other__profession",
                                                    "other__personality"))
    if not rows:
        return []
    others = {r.other.index for r in rows} | {person.index}
    people = {
        p.index: {"alignment": p.alignment, "personality": p.personality.code if p.personality else None}
        for p in Person.records.filter(settlement=person.settlement, index__in=others).select_related(
            "personality")
    }
    labels = dict(Relationship.Category.choices)
    order = list(Relationship.Category.values)
    for row in rows:
        seen = view(person.settlement.seed, row.other.index, person.index, people)
        row.their_view = labels[seen] if seen else None
    rows.sort(key=lambda r: (order.index(r.category), r.other.index))
    return rows

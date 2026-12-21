"""Which settlements use a rules entry.

A rules entry that a settlement uses must not be deleted: its people and
businesses point to it, either by a database link (race, class, deity,
profession, business type) or by slug inside their feats and spellcasting.
Deleting entries (the rules editor) and resetting to the SRD (rules/reset.py)
both ask here first.
"""
from django.db.models import Q

from .models import (
    BusinessType, CharacterClass, Deity, Domain, Familiar, Feat, Guild, Item, PersonalItem, Profession, Race, Resource, Role,
    Spell, DistrictType,
)


def _quoted(slug):
    """How a slug appears inside the stored JSON: "slug"."""
    return f'"{slug}"'


def settlements_using(entry):
    """The settlements (ordered by name) whose people or businesses use the entry."""
    from world.models import Business, District, Person, Settlement

    people = Person.records.none()
    businesses = Business.objects.none()
    settlements = Settlement.objects.none()
    if isinstance(entry, Race):
        people = Person.records.filter(race=entry)
        settlements = Settlement.objects.filter(
            Q(pk__in=Settlement.objects.filter(dominant_races=entry).values("pk"))
            | Q(pk__in=District.objects.filter(race=entry).values("settlement_id")))
    elif isinstance(entry, CharacterClass):
        people = Person.records.filter(character_class=entry)
    elif isinstance(entry, Deity):
        people = Person.records.filter(deity=entry)
        businesses = Business.objects.filter(deity=entry)
    elif isinstance(entry, Profession):
        people = Person.records.filter(profession=entry)
    elif isinstance(entry, BusinessType):
        businesses = Business.objects.filter(business_type=entry)
    elif isinstance(entry, Role):
        settlements = Settlement.objects.filter(offices__role=entry)
    elif isinstance(entry, Feat):
        people = Person.records.filter(feats__icontains=f'"slug": {_quoted(entry.slug)}')
    elif isinstance(entry, Item):
        people = Person.records.filter(equipment__icontains=f'"slug": {_quoted(entry.slug)}')
    elif isinstance(entry, PersonalItem):
        people = Person.records.filter(personal_items__icontains=f'"slug": {_quoted(entry.slug)}')
    elif isinstance(entry, Familiar):
        people = Person.records.filter(familiar=entry.slug)
    elif isinstance(entry, Guild):
        settlements = Settlement.objects.filter(offices__guild=entry)
    elif isinstance(entry, DistrictType):
        settlements = Settlement.objects.filter(districts__district_type=entry)
    elif isinstance(entry, Resource):
        settlements = Settlement.objects.filter(chosen_resources=entry)
    elif isinstance(entry, (Spell, Domain)):
        people = Person.records.filter(spellcasting__icontains=_quoted(entry.slug))
    ids = (set(people.values_list("settlement_id", flat=True))
           | set(businesses.values_list("settlement_id", flat=True))
           | set(settlements.values_list("pk", flat=True)))
    return list(Settlement.objects.filter(pk__in=ids).select_related("owner").order_by("name"))


def in_use(entries):
    """{entry: [settlements]} for the entries some settlement uses."""
    used = {}
    for entry in entries:
        settlements = settlements_using(entry)
        if settlements:
            used[entry] = settlements
    return used


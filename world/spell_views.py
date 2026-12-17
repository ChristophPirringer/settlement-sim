"""Spells worked out for a person who casts them (world/spell_caster.py,
engine/spell_rolls.py): one spell, and all the spells a caster can cast."""
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from rules.models import Spell
from rules.views import spell_context

from .models import Person, Settlement
from .sheet import casting_entries, prepare
from .spell_caster import caster_of, castable_spells


def _caster(request, pk, number):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(Person.objects.select_related(
        "race", "character_class", "profession", "deity", "partner"), settlement=settlement, index=number - 1)
    person.settlement = settlement
    prepare(person)
    if not casting_entries(person.spellcasting):
        raise Http404("Casts no spells.")
    return settlement, person


@login_required
def person_spell(request, pk, number, slug):
    """A spell as the person casts it; ?list= the class (spell list) they
    cast it with, if they have more than one."""
    settlement, person = _caster(request, pk, number)
    spell = get_object_or_404(Spell, slug=slug, is_active=True)
    caster = caster_of(person, spell, request.GET.get("list"))
    entry = caster.pop("entry")
    context = spell_context(request, spell, caster)
    context.update({"settlement": settlement, "person": person, "caster": caster, "entry": entry,
                    "class_name": _class_name(person, entry)})
    return render(request, "rules/spell_detail.html", context)


@login_required
def person_spells(request, pk, number):
    """Every spell the person can cast, by class and level, each worked out
    for them."""
    settlement, person = _caster(request, pk, number)
    lists = [{"entry": entry, "class_name": _class_name(person, entry), "levels": castable_spells(person, entry)}
             for entry in casting_entries(person.spellcasting)]
    return render(request, "world/person_spells.html", {"settlement": settlement, "person": person, "lists": lists})


def _class_name(person, entry):
    for cls, _levels in person.class_steps:
        if (cls.spellcasting or {}).get("list") == entry.get("list"):
            return cls.name
    return entry.get("list", "").title()

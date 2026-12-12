"""Editing pages: the character sheet of a person and a business.

Only the owner of the settlement may edit. Edits are saved even when they
break the rules; the sheet then lists the problems (world/sheet.py).
"""
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from .models import Business, Person, Settlement
from .sheet import prepare, recompute, sheet_warnings
from .sheet_forms import (
    BusinessForm, EquipmentFormSet, FeatFormSet, MagicForm, PersonalFormSet, PersonForm, SkillFormSet,
)


def _ranks(value):
    """Ranks as stored: 4 and 1.5, not Decimal("4.0")."""
    value = Decimal(value)
    return int(value) if value == value.to_integral_value() else float(value)


@login_required
def person_edit(request, pk, number):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(
        Person.objects.filter(settlement=settlement).select_related(
            "character_class", "race", "deity", "settlement"),
        index=number - 1,
    )
    prepare(person)
    magic = person.spellcasting or {}
    domain_count = ((person.character_class.spellcasting or {}).get("domains", 0)
                    if person.character_class else 0)
    if request.method == "POST":
        form = PersonForm(request.POST, instance=person)
        skills = SkillFormSet(request.POST, prefix="skills")
        feats = FeatFormSet(request.POST, prefix="feats")
        spells = MagicForm(request.POST, magic=magic, domain_count=domain_count, prefix="magic")
        equipment = EquipmentFormSet(request.POST, prefix="equipment")
        personal = PersonalFormSet(request.POST, prefix="personal")
        if all(part.is_valid() for part in (form, skills, feats, spells, equipment, personal)):
            person = form.save(commit=False)
            person.skills = {
                row["name"].strip(): _ranks(row["ranks"])
                for row in skills.cleaned_data
                if row and not row.get("DELETE") and row.get("name", "").strip()
            }
            person.feats = [
                {"slug": row["feat"], "choice": row.get("choice") or None, "source": row["source"],
                 "level": row.get("level")}
                for row in feats.cleaned_data
                if row and not row.get("DELETE") and row.get("feat")
            ]
            if "spells" in spells.fields:
                key = "known" if magic.get("style") == "spontaneous" else "spellbook"
                magic = dict(magic, **{key: spells.by_level()})
            if "domains" in spells.fields:
                magic = dict(magic, domains=sorted(spells.cleaned_data["domains"]))
            person.spellcasting = magic
            person.equipment = [
                {"slug": row["item"], "count": row["count"],
                 **({"masterwork": True} if row.get("masterwork") else {}),
                 **({"enhancement": row["enhancement"]} if row.get("enhancement") else {})}
                for row in equipment.cleaned_data
                if row and not row.get("DELETE") and row.get("item")
            ]
            person.personal_items = [
                {"slug": row["item"], "detail": row.get("detail", "")}
                for row in personal.cleaned_data
                if row and not row.get("DELETE") and row.get("item")
            ]
            recompute(person)  # class features, spells per day, caster level
            person.edited = True
            person.save()
            messages.success(request, _("Character sheet saved."))
            return redirect("world:person_detail", pk=settlement.pk, number=number)
    else:
        form = PersonForm(instance=person)
        skills = SkillFormSet(prefix="skills", initial=[
            {"name": name, "ranks": ranks}
            for name, ranks in sorted((person.skills or {}).items())])
        feats = FeatFormSet(prefix="feats", initial=[
            {"feat": f["slug"], "choice": f.get("choice") or "", "source": f.get("source", "manual"),
             "level": f.get("level")}
            for f in person.feats or ()])
        spells = MagicForm(magic=magic, domain_count=domain_count, prefix="magic")
        equipment = EquipmentFormSet(prefix="equipment", initial=[
            {"item": e["slug"], "count": e.get("count", 1), "masterwork": e.get("masterwork", False),
             "enhancement": e.get("enhancement")}
            for e in person.equipment or ()])
        personal = PersonalFormSet(prefix="personal", initial=[
            {"item": e["slug"], "detail": e.get("detail", "")} for e in person.personal_items or ()])
    return render(request, "world/person_edit.html", {
        "settlement": settlement, "person": person, "form": form,
        "skills": skills, "feats": feats, "spells": spells,
        "equipment": equipment, "personal": personal,
        "warnings": sheet_warnings(person),
    })


@login_required
def business_edit(request, pk, business_id):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    business = get_object_or_404(Business, pk=business_id, settlement=settlement)
    if request.method == "POST":
        old_type = business.business_type_id
        form = BusinessForm(request.POST, instance=business)
        if form.is_valid():
            with transaction.atomic():
                business = form.save(commit=False)
                if business.business_type_id != old_type:
                    # The next free number within the new type.
                    highest = Business.objects.filter(
                        settlement=settlement, business_type=business.business_type
                    ).aggregate(n=Max("number"))["n"] or 0
                    business.number = highest + 1
                business.edited = True
                business.save()
                staff = set(form.cleaned_data["staff"])
                if business.owner:
                    staff.add(business.owner)
                for person in business.staff.exclude(pk__in=[p.pk for p in staff]):
                    person.workplace = None
                    person.save(update_fields=["workplace"])
                Person.objects.filter(pk__in=[p.pk for p in staff]).update(workplace=business)
            messages.success(request, _("%(business)s saved.") % {"business": business})
            return redirect("world:business_list", pk=settlement.pk)
    else:
        form = BusinessForm(instance=business)
    chosen, available = staff_lists(form, business)
    return render(request, "world/business_edit.html", {
        "settlement": settlement, "business": business, "form": form,
        "staff_chosen": chosen, "staff_available": available,
    })


def staff_lists(form, business):
    """The two tables of the staff picker: (chosen, available), each a list of
    rows (dicts) in the order of the people's numbers. The chosen ones are those
    the form holds (after a failed save: what was sent). "workplace" is where the
    person works now, as saved."""
    selected = {str(pk) for pk in (form["staff"].value() or ())}
    people = form.fields["staff"].queryset.select_related(
        "race", "character_class", "profession",
        "workplace__business_type", "workplace__deity")
    chosen, available = [], []
    for person in people:
        row = {
            "pk": person.pk,
            "number": person.number,
            "name": person.full_name,
            "race": person.race.name,
            "age": person.age,
            "character_class": person.character_class.name if person.character_class_id else "",
            "level": person.level if person.character_class_id else "",
            "profession": person.profession.name if person.profession_id else "",
            "workplace": str(person.workplace) if person.workplace_id else "",
        }
        (chosen if str(person.pk) in selected else available).append(row)
    return chosen, available

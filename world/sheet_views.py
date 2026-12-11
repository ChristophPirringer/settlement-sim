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
from .sheet import recompute, sheet_warnings
from .sheet_forms import BusinessForm, FeatFormSet, MagicForm, PersonForm, SkillFormSet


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
    magic = person.spellcasting or {}
    domain_count = ((person.character_class.spellcasting or {}).get("domains", 0)
                    if person.character_class else 0)
    if request.method == "POST":
        form = PersonForm(request.POST, instance=person)
        skills = SkillFormSet(request.POST, prefix="skills")
        feats = FeatFormSet(request.POST, prefix="feats")
        spells = MagicForm(request.POST, magic=magic, domain_count=domain_count, prefix="magic")
        if all(part.is_valid() for part in (form, skills, feats, spells)):
            person = form.save(commit=False)
            person.skills = {
                row["name"].strip(): _ranks(row["ranks"])
                for row in skills.cleaned_data
                if row and not row.get("DELETE") and row.get("name", "").strip()
            }
            person.feats = [
                {"slug": row["feat"], "choice": row.get("choice") or None, "source": row["source"]}
                for row in feats.cleaned_data
                if row and not row.get("DELETE") and row.get("feat")
            ]
            if "spells" in spells.fields:
                key = "known" if magic.get("style") == "spontaneous" else "spellbook"
                magic = dict(magic, **{key: spells.by_level()})
            if "domains" in spells.fields:
                magic = dict(magic, domains=sorted(spells.cleaned_data["domains"]))
            person.spellcasting = magic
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
            {"feat": f["slug"], "choice": f.get("choice") or "", "source": f.get("source", "manual")}
            for f in person.feats or ()])
        spells = MagicForm(magic=magic, domain_count=domain_count, prefix="magic")
    return render(request, "world/person_edit.html", {
        "settlement": settlement, "person": person, "form": form,
        "skills": skills, "feats": feats, "spells": spells,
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
    return render(request, "world/business_edit.html", {
        "settlement": settlement, "business": business, "form": form,
    })

"""The organized groups of a settlement: the list, one group and editing it
(world/organizations.py)."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _, gettext_lazy

from engine import org_arms
from engine.demographics import community_size
from engine.organizations import has_groups

from .models import Business, Organization, Person, Settlement
from .organizations import RANK_LABELS, RANK_ORDER, leader, members, rank_label, sign_of

RANK_CHOICES = [(rank, RANK_LABELS[rank]) for rank in RANK_ORDER]


@login_required
def organization_list(request, pk):
    """Every group of the settlement, by kind, with its leader and size."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    rows = []
    for organization in settlement.organizations.select_related("base__business_type"):
        found = members(organization)
        rows.append({"organization": organization, "leader": leader(organization, found), "size": len(found),
                     "rank": rank_label(found[0].organization_rank) if found else ""})
    return render(request, "world/organization_list.html", {
        "settlement": settlement, "rows": rows, "size_name": community_size(settlement.population),
        "has_groups": has_groups(community_size(settlement.population)),
    })


@login_required
def organization_detail(request, pk, number):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    organization = get_object_or_404(Organization.objects.select_related("base__business_type"),
                                     settlement=settlement, number=number)
    found = members(organization)
    sign = sign_of(organization)
    return render(request, "world/organization_detail.html", {
        "settlement": settlement, "organization": organization, "sign": sign, "sign_words": org_arms.words(sign),
        "members": [(person, rank_label(person.organization_rank)) for person in found],
        "leader": found[0] if found else None,
    })


@login_required
def organization_sign_svg(request, pk, number):
    """The group's sign as a picture (engine/org_arms.py)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    organization = get_object_or_404(Organization, settlement=settlement, number=number)
    sign = sign_of(organization)
    if sign is None:
        raise Http404
    return HttpResponse(org_arms.svg(sign, prefix="g"), content_type="image/svg+xml")


class OrganizationForm(forms.ModelForm):
    """Its name and base; who belongs to it and their ranks come below."""

    add = forms.IntegerField(label=gettext_lazy("Add a person (their number)"), required=False, min_value=1)
    add_rank = forms.ChoiceField(label=gettext_lazy("Their rank"), choices=RANK_CHOICES, required=False)

    class Meta:
        model = Organization
        fields = ["name", "base"]
        labels = {"name": gettext_lazy("Name"), "base": gettext_lazy("Based at")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["base"].queryset = Business.objects.filter(settlement=self.instance.settlement).select_related(
            "business_type")
        self.fields["base"].required = False
        self.fields["name"].strip = True
        self.rows = members(self.instance)
        for person in self.rows:
            self.fields[f"rank_{person.pk}"] = forms.ChoiceField(
                label=person.full_name, choices=RANK_CHOICES, initial=person.organization_rank, required=False)
            self.fields[f"drop_{person.pk}"] = forms.BooleanField(label=_("Leaves"), required=False)

    def member_fields(self):
        return [(person, self[f"rank_{person.pk}"], self[f"drop_{person.pk}"]) for person in self.rows]

    def clean_add(self):
        number = self.cleaned_data.get("add")
        if number is None:
            return None
        person = Person.objects.filter(settlement=self.instance.settlement, index=number - 1).first()
        if person is None or not person.is_resident:
            raise forms.ValidationError(_("Nobody of that number lives here."))
        return person


@login_required
def organization_edit(request, pk, number):
    """Rename a group, move it, change ranks, let people leave or join. Only
    people who live in the settlement can join; someone who joins leaves
    their old group."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    organization = get_object_or_404(Organization, settlement=settlement, number=number)
    form = OrganizationForm(request.POST or None, instance=organization)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            organization = form.save(commit=False)
            organization.edited = True
            organization.save()
            for person in form.rows:
                if form.cleaned_data.get(f"drop_{person.pk}"):
                    Person.objects.filter(pk=person.pk).update(organization=None, organization_rank="")
                elif form.cleaned_data.get(f"rank_{person.pk}"):
                    Person.objects.filter(pk=person.pk).update(organization_rank=form.cleaned_data[f"rank_{person.pk}"])
            joining = form.cleaned_data.get("add")
            if joining:
                Person.objects.filter(pk=joining.pk).update(
                    organization=organization, organization_rank=form.cleaned_data.get("add_rank") or RANK_ORDER[-1])
        messages.success(request, _("The group was saved."))
        return redirect("world:organization_detail", pk=settlement.pk, number=organization.number)
    return render(request, "world/organization_edit.html", {
        "settlement": settlement, "organization": organization, "form": form})

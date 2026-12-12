"""The settlement roles page and editing one seat (engine/roles.py)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from engine.demographics import community_size
from engine.roles import SIZES
from rules.models import RoleCategory

from .models import Office, Settlement
from .sheet_forms import OfficeForm


@login_required
def role_list(request, pk):
    """Every seat of the settlement's roles, section by section; within a
    section the leading figures first, then notables, then the rest."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    offices = (settlement.offices
               .select_related("role", "holder__character_class", "holder__profession", "predecessor", "guild")
               .order_by("role__importance", "role__name", "guild__name", "seat"))
    sections = {category: [] for category in RoleCategory.values}
    roles = {}
    for office in offices:
        if office.role_id not in roles:
            roles[office.role_id] = (office.role, [])
            sections.setdefault(office.role.category, []).append(roles[office.role_id])
        roles[office.role_id][1].append(office)
    labels = dict(RoleCategory.choices)
    held = sum(1 for office in offices if office.holder_id)
    return render(request, "world/role_list.html", {
        "settlement": settlement,
        "sections": [(labels.get(key, key), rows) for key, rows in sections.items() if rows],
        "seat_count": len(offices), "held": held, "vacant": len(offices) - held,
        "size_name": community_size(settlement.population),
        "size": SIZES[community_size(settlement.population)],
    })


@login_required
def office_edit(request, pk, office_id):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    office = get_object_or_404(Office.objects.select_related("role"), pk=office_id, settlement=settlement)
    form = OfficeForm(request.POST or None, instance=office)
    if request.method == "POST" and form.is_valid():
        office = form.save(commit=False)
        office.edited = True
        office.save()
        messages.success(request, _("Role saved."))
        return redirect("world:role_list", pk=settlement.pk)
    return render(request, "world/office_edit.html", {"settlement": settlement, "office": office, "form": form})

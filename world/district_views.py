"""The districts of a settlement: the list and one district
(world/districts.py, engine/districts.py)."""
from collections import Counter
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _

from rules.models import DistrictType

from .districts import ensure_districts
from .models import District, Settlement

DISTRICTS_PER_PAGE = 100


def layout_notes(settlement):
    """How the town's frame reads: walls, water, river."""
    from engine.districts import direction

    layout = settlement.layout or {}
    notes = [_("walled") if layout.get("walled") else _("without walls")]
    if layout.get("island"):
        notes.append(_("water all round"))
    elif layout.get("water_side") is not None:
        notes.append(_("the water to the %(dir)s") % {"dir": _(direction(layout["water_side"])).lower()})
    if layout.get("river") is not None:
        notes.append(_("a river flowing %(dir)s through the centre")
                     % {"dir": _(direction(layout["river"])).lower()})
    return notes


def district_summary(settlement):
    """For the settlement page: {"count", "types": [(type, count)], "notes"},
    or None below small town."""
    ensure_districts(settlement)
    counts = Counter(settlement.districts.values_list("district_type", flat=True))
    if not counts:
        return None
    types = {t.pk: t for t in DistrictType.objects.filter(pk__in=counts)}
    return {"count": sum(counts.values()),
            "types": sorted(((types[pk], n) for pk, n in counts.items()), key=lambda row: (-row[1], row[0].name)),
            "notes": layout_notes(settlement)}


@login_required
def district_list(request, pk):
    """All districts of a settlement, from the centre outwards; ?type=
    shows only those of one type."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    ensure_districts(settlement)
    districts = settlement.districts.select_related("district_type", "race")
    filters, labels = {}, []
    if request.GET.get("type"):
        filters["type"] = request.GET["type"]
        districts = districts.filter(district_type__slug=filters["type"])
        district_type = DistrictType.objects.filter(slug=filters["type"]).first()
        labels.append((_("Type"), district_type.name if district_type else filters["type"]))
    page = Paginator(districts, DISTRICTS_PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "world/district_list.html", {
        "settlement": settlement, "page": page, "notes": layout_notes(settlement),
        "filter_labels": labels, "filter_query": urlencode(filters),
        "total": settlement.districts.count(),
    })


@login_required
def district_detail(request, pk, number):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    ensure_districts(settlement)
    district = settlement.districts.select_related("district_type", "race").filter(number=number).first()
    if district is None:
        raise Http404("No such district.")
    neighbours = list(settlement.districts.filter(number__in=district.neighbours).select_related("district_type"))
    return render(request, "world/district_detail.html", {
        "settlement": settlement, "district": district, "neighbours": neighbours,
        "share": round(100 * district.adults / settlement.population, 1),
    })

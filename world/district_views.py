"""The districts of a settlement: the list and one district
(world/districts.py, engine/districts.py)."""
from collections import Counter
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _

from rules.models import BusinessType, DistrictType

from .districts import ensure_districts
from .models import District, Person, Presence, Settlement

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
    # Its businesses by trade, most first; with people they link to the
    # businesses themselves.
    counts = district.businesses or {}
    types = {t.slug: t for t in BusinessType.objects.filter(slug__in=counts)}
    groups = {}
    for slug, count in counts.items():
        if slug in types:
            groups.setdefault(types[slug].get_trade_group_display(), []).append((types[slug], count))
    trades = sorted(((label, sorted(rows, key=lambda row: (-row[1], row[0].name)), sum(n for _t, n in rows))
                     for label, rows in groups.items()), key=lambda group: (-group[2], group[0]))
    # Who lives there (step 3): inhabitants by race, households, children.
    residents = Person.records.filter(district=district, presence=Presence.RESIDENT)
    children = Person.records.filter(district=district, presence=Presence.CHILD).count()
    race_mix = list(residents.order_by().values_list("race__slug", "race__name").annotate(n=Count("id"))
                    .order_by("-n", "race__name"))
    total = sum(n for _s, _name, n in race_mix)
    return render(request, "world/district_detail.html", {
        "residents": {
            "adults": total, "children": children,
            "households": residents.order_by().values("household").distinct().count(),
            "races": [(slug, name, n, round(100 * n / total)) for slug, name, n in race_mix],
        } if total else None,
        "settlement": settlement, "district": district, "neighbours": neighbours,
        "share": round(100 * district.adults / settlement.population, 1),
        "trades": trades, "streets": district.streets.select_related("business_type").order_by("-count", "name"),
        "has_people": settlement.people.exists(),
    })

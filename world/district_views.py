"""The districts of a settlement: the list and one district
(world/districts.py, engine/districts.py)."""
from collections import Counter
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.utils.translation import gettext as _

from engine.heraldry import svg as arms_svg
from engine.schedules import SLOTS, STEP
from rules.editor import SymbolPicker
from rules.map_symbols import SYMBOLS, symbol_choices
from rules.models import BusinessType, DistrictType

from . import schedules
from .districts import ensure_districts, recount
from .map_symbols import business_symbols, marker_rows
from .marks import is_bookmarked, page_marks
from .heraldry import arms_of
from .models import District, MarkKind, Person, Presence, Settlement
from .sheet_forms import DistrictForm, MoveHouseholdForm
from .townmap import (
    building_info, building_titles, district_info, district_rows, ensure_homes, ensure_map, harbour_place, legend, open_places,
    place_kinds, render_svg, seat_rows, street_lookup,
)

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


SUMMARY_NAMES = 6  # district names shown per type on the settlement page


def district_summary(settlement):
    """For the settlement page: {"count", "types": [(type, count, [district],
    more)], "notes"}, or None below small town. Each type lists its first
    SUMMARY_NAMES districts by name; more is how many it leaves out."""
    ensure_districts(settlement)
    by_type = {}
    for district in settlement.districts.select_related("district_type").order_by("number"):
        by_type.setdefault(district.district_type, []).append(district)
    if not by_type:
        return None
    rows = sorted(((t, len(ds), ds[:SUMMARY_NAMES], max(0, len(ds) - SUMMARY_NAMES)) for t, ds in by_type.items()),
                  key=lambda row: (-row[1], row[0].name))
    return {"count": sum(row[1] for row in rows), "types": rows, "notes": layout_notes(settlement)}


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
        **page_marks(settlement, MarkKind.DISTRICT, str(district.number)),
    })


@login_required
def district_edit(request, pk, number):
    """Rename a district and its streets. The names are kept when the
    districts are made again, as long as the district stays the same (number,
    type, race)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    ensure_districts(settlement)
    district = get_object_or_404(settlement.districts.select_related("district_type"), number=number)
    form = DistrictForm(request.POST or None, district=district)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if form.cleaned_data["name"] != district.name:
                district.name = form.cleaned_data["name"]
                district.edited = True
                district.save(update_fields=["name", "edited"])
            for street in form.streets:
                name = form.cleaned_data[f"street-{street.pk}"]
                if name != street.name:
                    street.name, street.edited = name, True
                    street.save(update_fields=["name", "edited"])
        messages.success(request, _("%(district)s saved.") % {"district": district.name})
        return redirect("world:district_detail", pk=settlement.pk, number=district.number)
    return render(request, "world/district_edit.html", {
        "settlement": settlement, "district": district, "form": form})


@login_required
@require_POST
def household_move(request, pk, number):
    """Move a person's whole household (children too) to another district.
    Its people count as edited by hand: generating again asks first."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(Person.records.filter(settlement=settlement), index=number - 1)
    if not person.household:
        raise Http404("This person has no household.")
    form = MoveHouseholdForm(request.POST, settlement=settlement)
    if form.is_valid():
        target = form.cleaned_data["district"]
        members = Person.records.filter(settlement=settlement, household=person.household)
        before = set(members.exclude(district=None).values_list("district__number", flat=True))
        with transaction.atomic():
            members.update(district=target, edited=True)
            recount(settlement, before | {target.number})
        messages.success(request, _("The household now lives in %(district)s.") % {"district": target.name})
    else:
        messages.error(request, _("Choose a district."))
    return redirect("world:person_detail", pk=settlement.pk, number=number)


@login_required
def town_map(request, pk):
    """The town map: districts, walls, roads, water; a click on a district
    shows who lives and works there (world/townmap.py)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    data = ensure_map(settlement)
    homes = ensure_homes(settlement, data)
    districts = district_rows(settlement)
    places = open_places(settlement, data, districts)
    kinds = place_kinds()
    # After the open places, as world/townmap.py harbour_index() counts.
    harbour = harbour_place(settlement, data)
    if harbour:
        places.append(harbour)
    marked = set(settlement.bookmarks.filter(kind=MarkKind.PLACE, lost=False).values_list("key", flat=True))
    symbols = business_symbols(settlement, data, homes)
    # The settlement's banner in the corner (world/heraldry.py): drawn only from
    # checked values (engine/heraldry.py clean()), never from the owner's text.
    banner = arms_svg(arms_of(settlement), banner=True, prefix="banner")
    return render(request, "world/town_map.html", {
        "settlement": settlement, "symbols": symbols, "banner": banner, "markers": marker_rows(settlement),
        "marker_form": SymbolPicker(choices=symbol_choices()).render("symbol", "pin"),
        "symbol_paths": {key: path for key, (_name, path) in SYMBOLS.items()},
        "svg": render_svg(data, districts, street_lookup(settlement), homes, building_titles(settlement, homes),
                          settlement.seed, places),
        "places": [{"name": place["name"], "kind": kinds.get(place["kind"], place["kind"]), "text": place["text"],
                    **{key: place[key] for key in ("facts", "quayside", "trades", "officials", "more") if key in place},
                    "mark": {"kind": MarkKind.PLACE.value, "key": str(index), "on": str(index) in marked},
                    "landmarks": [landmark["name"][:1].upper() + landmark["name"][1:]
                                  for landmark in place["landmarks"]]} for index, place in enumerate(places)],
        "buildings": bool(data.get("lots")), "homes": bool(homes),
        "building_url": reverse("world:map_building", args=[settlement.pk, 0])[:-2],
        "info": district_info(settlement, districts),
        "seats": seat_rows(settlement, data, homes),
        "legend": legend(districts),
        "peoples": [{**kind, "index": n} for n, kind in enumerate(symbols["kinds"]) if kind["race"]],
        "walled": bool(data.get("wall")),
        "river": bool(data.get("river")),
        "harbour": bool(harbour),
        "water": any(cell["k"] == "water" for cell in data["cells"]),
        "has_streets": bool(data["streets"]),
        "day_legend": schedules.legend_rows() if schedules.has_day(settlement) else None,
        "day_texts": {"none": _("Generate the people first: then the map shows where they are."),
                      "failed": _("The day could not be made. Reload the page and try again."),
                      "crowd": _("%s people: click to look closer"), "on_the_way_to": _("On the way to"),
                      "whole_day": _("The whole day")},
        "texts": {"type": _("Type"), "wealth": _("Wealth"), "adults": _("Adults"), "where": _("Where"),
                  "residents": _("Residents"), "streets": _("Streets"), "trades": _("Main trades"),
                  "businesses": _("Businesses"), "open": _("District page"),
                  "people": _("List the residents"), "more": _("more"), "district": _("District"),
                  "owner": _("Owner"), "staff": _("Staff"), "street": _("Street"),
                  "household": _("Household"), "nobody": _("Nobody lives or works here."),
                  "building": _("Building"), "landmarks": _("Landmarks"), "sea_trades": _("Trades on the water"),
                  "officials": _("Officials"), "quayside": _("By the quay"),
                  "bookmark": _("Bookmark"), "unbookmark": _("Remove bookmark"),
                  "stale": _("The map has changed since this marker was "
                  "placed: check that it still stands where it should."),
                  "edit": _("Edit"), "move": _("Move"), "delete": _("Delete"), "really": _("Yes, delete it"), "cancel": _("Cancel"),
                  "new_marker": _("New marker"), "edit_marker": _("Edit the marker"),
                  "pick_spot": _("Click the spot on the map. Esc cancels."),
                  "marker_failed": _("The marker could not be saved. Reload the page and try again."),
                  "bookmark_failed": _("The bookmark could not be saved. Reload the page and try again."),
                  "inside_at": _("Inside at %s"), "nobody_now": _("Nobody is inside at this time."),
                  "more_inside": _("%s more inside")},
    })


@login_required
def map_building(request, pk, index):
    """One building of the map as JSON: its business and who lives there."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    lots = (settlement.map_data or {}).get("lots") or []
    if not 0 <= index < len(lots):
        raise Http404("No such building.")
    homes = ensure_homes(settlement, settlement.map_data)
    info = building_info(settlement, homes.get(index), lots[index], index, has_homes=bool(homes))
    info["mark"]["on"] = is_bookmarked(settlement, info["mark"]["kind"], info["mark"]["key"])
    # With a time of day (?t=, half hours): who is inside then.
    slot = request.GET.get("t", "")
    day = schedules.cached_day(settlement.pk) if slot.isdigit() and int(slot) < SLOTS else None
    if day is not None:
        info["now"] = schedules.people_in(settlement, day, index, int(slot))
        info["now"]["time"] = schedules.clock(int(slot) * STEP)
    return JsonResponse(info)

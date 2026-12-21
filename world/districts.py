"""The districts of a settlement: planned from its inputs and figures
(engine/districts.py) and stored as District rows, with their business
counts and their streets.

They never need the people, so every settlement from small town up has them,
up to 2,000,000. Without people they are remade whenever the inputs, the
business counts or the district rules change (ensure_districts, from the
settlement pages); with people they are made together with them
(world/generation.py), so the people's and businesses' districts stay valid
until the next generation.
"""
import hashlib
import json
from collections import Counter

from django.db import transaction
from django.db.models import Count, Max

from engine import harbour as harbours
from engine.districts import place_businesses, plan_districts, street_names
from engine.race_buildings import ensure_quarter
from engine.rng import make_rng
from rules.models import BusinessType, DistrictType, DistrictTypeWeightRule, Guild, Race, RulesSettings
from rules.weighting import district_type_weights

from .marks import refresh as refresh_marks, settle as settle_marks
from .models import District, MarkKind, Settlement, Street
from .previews import business_rows, holy_site_rows, race_counts


def district_catalog(parameters, tags):
    """The active district types as engine/districts.py expects them, with
    their weight after the weight rules: {slug: {...}}."""
    types = list(DistrictType.objects.filter(is_active=True).prefetch_related("weight_rules"))
    weights = district_type_weights(types, parameters, tags)
    return {
        t.slug: {"name": t.name, "weight": weights[t.slug], "rings": t.rings, "wealth": t.wealth,
                 "wealth_spread": t.wealth_spread, "min_size": t.min_size, "minimum": t.minimum,
                 "max_count": t.max_count, "max_share": t.max_share, "racial": t.racial,
                 "waterfront": t.waterfront, "names": t.names, "trades": t.trades or {}}
        for t in types
    }


def business_type_counts(settlement):
    """{type slug: count} of the settlement's businesses and holy sites, the
    same numbers as the settlement page and the generator."""
    counts = Counter()
    rows, _ruled_out = business_rows(settlement)
    for row in rows + holy_site_rows(settlement):
        counts[row["slug"]] += row["count"]
    return dict(counts)


def plan(settlement, type_counts=None):
    """(layout, [district dicts], {(district number, type slug): (street
    name, businesses on it)}) for the settlement as it is now. Each district carries
    "businesses": {type slug: count}. type_counts: the businesses to place
    (default: business_type_counts)."""
    parameters = settlement.effective_parameters
    tags = settlement.tag_set
    counts, _dominant = race_counts(settlement)
    race_names = dict(Race.objects.values_list("slug", "name"))
    settings = RulesSettings.current()
    catalog = district_catalog(parameters, tags)
    layout, districts = plan_districts(
        settlement.seed, settlement.population, catalog, tags, parameters, counts, race_names,
        settings.inhabitants_per_district, settlement.layout_options or {})
    if not districts:
        return layout, districts, {}
    if type_counts is None:
        type_counts = business_type_counts(settlement)
    trades = {slug: {"group": group, "nuisance": nuisance, "street": street, "placement": placement}
              for slug, group, nuisance, street, placement in BusinessType.objects.values_list(
                  "slug", "trade_group", "nuisance", "street", "placement")}
    # Where the harbour will lie, so its businesses are given to that district.
    wharf = harbours.plan(tags, 0, settlement.population)
    if wharf:
        from engine.townmap import build_map

        from .generation import GENERATION_LIMIT

        harbour = build_map(settlement.seed,
                            [{**d, "waterfront": catalog[d["type"]]["waterfront"]} for d in districts],
                            {**layout, "harbour": wharf}, population=settlement.population,
                            lots=settlement.population <= GENERATION_LIMIT, harbour_only=True)
        if harbour:
            layout["harbour_district"] = harbour["d"]
    guild_types = {slug for guild in Guild.objects.filter(is_active=True) for slug in guild.businesses or ()}
    placed = place_businesses(settlement.seed, districts, type_counts, trades, catalog, layout,
                              parameters.get("development", 50), guild_types)
    if "harbour_district" in layout:
        harbours.ensure_row(placed, next(i for i, d in enumerate(districts)
                                         if d["number"] == layout["harbour_district"]))
    ensure_quarter(placed, districts, dict(BusinessType.objects.filter(
        slug__in=type_counts).exclude(race=None).values_list("slug", "race__slug")))
    for district, businesses in zip(districts, placed):
        district["businesses"] = businesses
    names = street_names(settlement.seed, districts, placed, trades, settings.street_minimum)
    streets = {(districts[i]["number"], slug): street for (i, slug), street in names.items()}
    return layout, districts, streets


def districts_fingerprint(settlement, type_counts):
    """A hash of everything the districts follow from: the settlement's
    inputs (as for its people), its business counts, and the district,
    trade and guild rules data."""
    from .generation import settlement_fingerprint

    def changed(model):
        data = model.objects.aggregate(count=Count("pk"), changed=Max("updated_at"))
        return [data["count"], str(data["changed"])]

    settings = RulesSettings.current()
    data = {
        "settlement": settlement_fingerprint(settlement),
        "businesses": sorted(type_counts.items()),
        "settings": [settings.inhabitants_per_district, settings.street_minimum],
        "types": changed(DistrictType), "trades": changed(BusinessType), "guilds": changed(Guild),
        "rules": list(DistrictTypeWeightRule.objects.order_by("pk").values_list(
            "district_type_id", "requires_tag", "forbids_tag", "boost_tag", "parameter", "strength")),
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def store_districts(settlement, type_counts=None):
    """Replace the settlement's districts and streets with freshly planned
    ones. type_counts: the businesses to place (default: the settlement's
    figures; the generator passes its own, which are the same).
    Returns ({number: District}, {(number, type slug): Street})."""
    if type_counts is None:
        type_counts = business_type_counts(settlement)
    layout, planned, street_plan = plan(settlement, type_counts)
    types = {t.slug: t for t in DistrictType.objects.filter(slug__in={d["type"] for d in planned})}
    races = {r.slug: r for r in Race.objects.filter(slug__in={d["race"] for d in planned if d["race"]})}
    trades = {t.slug: t for t in BusinessType.objects.filter(slug__in={slug for _n, slug in street_plan})}
    fingerprint = districts_fingerprint(settlement, type_counts)
    with transaction.atomic():
        # Names given by hand stay where the district is still the same: the
        # same number, type and race (a street: the same trade there too).
        renamed = {(number, type_id, race_id): name for number, type_id, race_id, name in
                   settlement.districts.filter(edited=True).values_list(
                       "number", "district_type_id", "race_id", "name")}
        renamed_streets = {(number, type_id, race_id, trade): name
                           for number, type_id, race_id, trade, name in Street.objects.filter(
                               district__settlement=settlement, edited=True).values_list(
                               "district__number", "district__district_type_id", "district__race_id",
                               "business_type__slug", "name")}
        refresh_marks(settlement, [MarkKind.DISTRICT])
        settlement.districts.all().delete()
        rows = []
        for d in planned:
            key = (d["number"], types[d["type"]].pk, races[d["race"]].pk if d["race"] else None)
            rows.append(District(
                settlement=settlement, number=d["number"], district_type=types[d["type"]],
                race=races.get(d["race"]), name=renamed.get(key, d["name"]), edited=key in renamed,
                ring=d["ring"], angle=d["angle"], wealth=d["wealth"], adults=d["adults"],
                neighbours=d["neighbours"], businesses=d.get("businesses", {})))
        rows = District.objects.bulk_create(rows, batch_size=1000)
        by_number = {row.number: row for row in rows}

        def street(number, slug, name, on):
            district = by_number[number]
            kept = renamed_streets.get((number, district.district_type_id, district.race_id, slug))
            return Street(district=district, business_type=trades[slug], name=kept or name, count=on,
                          edited=kept is not None)

        streets = Street.objects.bulk_create([
            street(number, slug, name, on) for (number, slug), (name, on) in sorted(street_plan.items())
        ], batch_size=1000)
        settle_marks(settlement, [MarkKind.DISTRICT])
        # update() instead of save(), so "last changed" does not move.
        Settlement.objects.filter(pk=settlement.pk).update(districts_fingerprint=fingerprint, layout=layout)
    settlement.districts_fingerprint, settlement.layout = fingerprint, layout
    return by_number, {(street.district.number, street.business_type.slug): street for street in streets}


def place_rows(seed, keys, districts, streets):
    """The district and street of each generated business: {(type slug,
    number): (District, Street or None)}. Each type's businesses are dealt
    to its districts by their counts, the numbers shuffled first, so
    "Bakers #1" is not always in the centre; in a district with a street of
    the trade, the first Street.count of them lie on it, the rest elsewhere
    in the district."""
    by_type = {}
    for slug, number in keys:
        by_type.setdefault(slug, []).append(number)
    places = {}
    for slug, numbers in sorted(by_type.items()):
        numbers = sorted(numbers)
        make_rng(seed, "business places", slug).shuffle(numbers)
        slots = []
        for _n, district in sorted(districts.items()):
            street = streets.get((district.number, slug))
            on = street.count if street else 0
            slots += [(district, street if i < on else None) for i in range(district.businesses.get(slug, 0))]
        for number, slot in zip(numbers, slots):
            places[(slug, number)] = slot
    return places


def ensure_districts(settlement):
    """Make sure the stored districts match the settlement. Without people
    they are remade when anything they follow from has changed; with
    people they stay as generated (the page marks the people as outdated
    instead), unless there are none at all yet."""
    if settlement.people.exists() and settlement.districts.exists():
        return
    type_counts = business_type_counts(settlement)
    if settlement.districts_fingerprint != districts_fingerprint(settlement, type_counts):
        store_districts(settlement, type_counts)


def recount(settlement, numbers=None):
    """After a hand edit: set the adults, business counts and street counts
    of the given districts (default: all) from who and what is actually
    there. Only for settlements with people; without them the counts are the
    plan."""
    from .models import Business, Person, Presence

    districts = settlement.districts.all()
    if numbers is not None:
        districts = districts.filter(number__in=numbers)
    districts = list(districts)
    ids = [d.pk for d in districts]
    adults = dict(Person.records.filter(district_id__in=ids, presence=Presence.RESIDENT).order_by()
                  .values_list("district_id").annotate(n=Count("id")))
    counts = {}
    for district_id, slug, n in (Business.objects.filter(district_id__in=ids).order_by()
                                 .values_list("district_id", "business_type__slug").annotate(n=Count("id"))):
        counts.setdefault(district_id, {})[slug] = n
    for district in districts:
        district.adults = adults.get(district.pk, 0)
        district.businesses = dict(sorted(counts.get(district.pk, {}).items()))
    District.objects.bulk_update(districts, ["adults", "businesses"])
    on = dict(Business.objects.filter(street__district_id__in=ids).order_by()
              .values_list("street_id").annotate(n=Count("id")))
    streets = list(Street.objects.filter(district_id__in=ids))
    for row in streets:
        row.count = on.get(row.pk, 0)
    Street.objects.bulk_update(streets, ["count"])

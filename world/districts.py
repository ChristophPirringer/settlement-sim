"""The districts of a settlement: planned from its inputs and figures
(engine/districts.py) and stored as District rows.

They never need the people, so every settlement from small town up has them,
up to 2,000,000. Without people they are remade whenever the inputs or the
district rules change (ensure_districts, from the settlement pages); with
people they are made together with them (world/generation.py), so the
people's districts stay valid until the next generation.
"""
import hashlib
import json

from django.db import transaction
from django.db.models import Count, Max

from engine.districts import plan_districts
from rules.models import DistrictType, DistrictTypeWeightRule, Race, RulesSettings
from rules.weighting import district_type_weights

from .models import District, Settlement
from .previews import race_counts


def district_catalog(parameters, tags):
    """The active district types as engine/districts.py expects them, with
    their weight after the weight rules: {slug: {...}}."""
    types = list(DistrictType.objects.filter(is_active=True).prefetch_related("weight_rules"))
    weights = district_type_weights(types, parameters, tags)
    return {
        t.slug: {"name": t.name, "weight": weights[t.slug], "rings": t.rings, "wealth": t.wealth,
                 "wealth_spread": t.wealth_spread, "min_size": t.min_size, "minimum": t.minimum,
                 "max_count": t.max_count, "max_share": t.max_share, "racial": t.racial,
                 "waterfront": t.waterfront, "names": t.names}
        for t in types
    }


def plan(settlement):
    """(layout, [district dicts]) for the settlement as it is now."""
    parameters = settlement.effective_parameters
    tags = settlement.tag_set
    counts, _dominant = race_counts(settlement)
    race_names = dict(Race.objects.values_list("slug", "name"))
    return plan_districts(
        settlement.seed, settlement.population, district_catalog(parameters, tags), tags, parameters,
        counts, race_names, RulesSettings.current().inhabitants_per_district)


def districts_fingerprint(settlement):
    """A hash of everything the districts follow from: the settlement's
    inputs (as for its people) and the district rules data."""
    from .generation import settlement_fingerprint

    types = DistrictType.objects.aggregate(count=Count("pk"), changed=Max("updated_at"))
    data = {
        "settlement": settlement_fingerprint(settlement),
        "per_district": RulesSettings.current().inhabitants_per_district,
        "types": [types["count"], str(types["changed"])],
        "rules": list(DistrictTypeWeightRule.objects.order_by("pk").values_list(
            "district_type_id", "requires_tag", "forbids_tag", "boost_tag", "parameter", "strength")),
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def store_districts(settlement):
    """Replace the settlement's districts with freshly planned ones.
    Returns {number: District}."""
    layout, planned = plan(settlement)
    types = {t.slug: t for t in DistrictType.objects.filter(slug__in={d["type"] for d in planned})}
    races = {r.slug: r for r in Race.objects.filter(slug__in={d["race"] for d in planned if d["race"]})}
    fingerprint = districts_fingerprint(settlement)
    with transaction.atomic():
        settlement.districts.all().delete()
        rows = District.objects.bulk_create([
            District(settlement=settlement, number=d["number"], district_type=types[d["type"]],
                     race=races.get(d["race"]), name=d["name"], ring=d["ring"], angle=d["angle"],
                     wealth=d["wealth"], adults=d["adults"], neighbours=d["neighbours"])
            for d in planned
        ], batch_size=1000)
        # update() instead of save(), so "last changed" does not move.
        Settlement.objects.filter(pk=settlement.pk).update(districts_fingerprint=fingerprint, layout=layout)
    settlement.districts_fingerprint, settlement.layout = fingerprint, layout
    return {row.number: row for row in rows}


def ensure_districts(settlement):
    """Make sure the stored districts match the settlement. Without people
    they are remade when anything they follow from has changed; with
    people they stay as generated (the page marks the people as outdated
    instead), unless there are none at all yet."""
    if settlement.people.exists() and settlement.districts.exists():
        return
    if settlement.districts_fingerprint != districts_fingerprint(settlement):
        store_districts(settlement)

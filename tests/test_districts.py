"""Districts: the engine (count, types, racial quarters, layout, names), the
rules data, storing them for a settlement and the pages
(engine/districts.py, world/districts.py, world/district_views.py)."""
import json
import random
import time

import pytest
from django.urls import reverse

from engine.districts import (
    CENTRE, OUTER, OUTSIDE, TRADE_GROUPS, district_count, draw_types, has_districts, neighbours,
    place_angles, plan_districts, quarter_counts, ring_capacities, validate_district_type,
)
from engine.parameters import full_tags, with_defaults
from rules.management.commands.load_srd import DATA_DIR
from rules.models import BusinessType, DistrictType, Race, RulesSettings, TradeGroup
from rules.usage import settlements_using
from world.districts import district_catalog, ensure_districts, plan
from world.models import District, Settlement

# --- the engine, with a small made-up catalogue ------------------------------------


def _type(rings, weight=1.0, **extra):
    return {"name": extra.pop("name", "Type"), "weight": weight, "rings": rings, "wealth": 50,
            "wealth_spread": 10, "min_size": "", "minimum": 0, "max_count": None, "max_share": None,
            "racial": False, "waterfront": False, "names": [], **extra}


CATALOG = {
    "market": _type([0], 0.5, minimum=1, names=["Market", "Old Market"]),
    "craft": _type([1, 2], 4, minimum=1, names=["{dir} Ward", "Smithfield"]),
    "docks": _type([2, 1, 3], 1.5, minimum=1, waterfront=True, names=["Docks"]),
    "castle": _type([0, 1], 1, max_count=1, names=["Castle"]),
    "slums": _type([2, 3], 2, max_share=0.25, names=["Rookery"]),
    "rich": _type([1], 1, min_size="Large city", names=["Highside"]),
    "quarter": _type([1, 2], 1, racial=True, names=["{race} Quarter"]),
}
PARAMETERS = with_defaults({})


def test_districts_start_at_small_town_and_grow_without_limit():
    rng = random.Random(1)
    assert not has_districts(900) and district_count(rng, 900) == 0
    assert has_districts(901) and district_count(rng, 901) == 2
    assert district_count(random.Random(2), 10_000) == 4
    # About population / 3,000, give or take a tenth.
    assert 600 <= district_count(random.Random(3), 2_000_000) <= 734
    assert district_count(random.Random(4), 100_000, per_district=1_000) >= 90


def test_types_with_a_minimum_come_first_inner_rings_first():
    types = draw_types(random.Random(1), 2, CATALOG, "Small town")
    assert [slug for slug, _race in types] == ["market", "craft"]
    types = draw_types(random.Random(1), 3, CATALOG, "Small town")
    assert [slug for slug, _race in types] == ["market", "craft", "docks"]


def test_caps_and_sizes_hold():
    for seed in range(20):
        types = [slug for slug, _race in draw_types(random.Random(seed), 40, CATALOG, "Small city")]
        assert len(types) == 40
        assert types.count("castle") <= 1
        assert types.count("slums") <= 10  # a quarter of 40
        assert "rich" not in types  # only from large city up
        assert "quarter" not in types  # racial quarters are never drawn


def test_racial_quarters_follow_the_segregation_slider():
    races = {"human": 8_000, "dwarf": 1_500, "elf": 400, "gnome": 100}  # gnomes under 5%
    assert quarter_counts(races, 60, 2_500, 10) == {}
    quarters = quarter_counts(races, 100, 2_500, 10)
    assert set(quarters) == {"dwarf"}  # never the largest race; elves are 4%
    assert quarters["dwarf"] == 1  # 1,500 of 2,500 a district
    more = quarter_counts({"human": 50_000, "dwarf": 20_000}, 100, 3_000, 30)
    assert more["dwarf"] == 7  # all 20,000 live in their quarters
    assert quarter_counts({"human": 50_000, "dwarf": 20_000}, 70, 3_000, 30)["dwarf"] < 7
    assert quarter_counts({"human": 50_000, "dwarf": 20_000}, 100, 3_000, 2)["dwarf"] == 2  # room
    types = draw_types(random.Random(1), 10, CATALOG, "Small city", {"human": 25_000, "dwarf": 5_000}, 100)
    assert types.count(("quarter", "dwarf")) == 2


def test_rings_fill_from_the_centre():
    assert ring_capacities(2, walled=True) == {0: 1, 1: 0, 2: 1, 3: 0}
    capacity = ring_capacities(100, walled=True)
    assert sum(capacity.values()) == 100 and capacity[OUTSIDE] == 15 and capacity[CENTRE] == 5
    assert ring_capacities(100, walled=False)[OUTSIDE] == 0


def test_neighbours_go_both_ways_and_the_centre_touches_the_inner_ring():
    rings = [0, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2]
    angles = [0, 0, 90, 180, 270, 0, 60, 120, 180, 240, 300]
    links = neighbours(rings, angles)
    for i, linked in enumerate(links):
        assert i not in linked
        assert all(i in links[j] for j in linked)
    assert links[0] == [1, 2, 3, 4]
    assert 2 in links[1] and 4 in links[1] and 3 not in links[1]  # round the ring
    assert 5 in links[1] and 8 not in links[1]  # the ring outside, where it overlaps


def test_waterfront_districts_face_the_water():
    types = [("docks", None), ("craft", None), ("slums", None), ("slums", None)]
    layout = {"water_side": 200.0, "river": None}
    angles = place_angles(random.Random(5), types, [OUTER] * 4, CATALOG, layout)
    assert angles[0] == 200.0


def test_the_plan_is_complete_reproducible_and_adds_up():
    tags = full_tags(["coastal", "fortress"])
    layout, districts = plan_districts(7, 30_000, CATALOG, tags, PARAMETERS, {"human": 30_000}, {})
    assert (layout, districts) == plan_districts(7, 30_000, CATALOG, tags, PARAMETERS, {"human": 30_000}, {})
    assert layout["walled"] is True and layout["water_side"] is not None
    assert [d["number"] for d in districts] == list(range(1, len(districts) + 1))
    assert sum(d["adults"] for d in districts) == 30_000
    assert len({d["name"] for d in districts}) == len(districts)
    assert all(0 <= d["wealth"] <= 100 for d in districts)
    assert districts[0]["ring"] == CENTRE and districts[0]["type"] == "market"
    rings = [d["ring"] for d in districts]
    assert rings == sorted(rings)
    assert plan_districts(7, 900, CATALOG, tags, PARAMETERS) == ({}, [])


def test_names_repeat_with_a_number_when_they_run_out():
    catalog = {"craft": _type([1, 2], 1, minimum=0, names=["Ward"])}
    _layout, districts = plan_districts(3, 20_000, catalog, set(), PARAMETERS)
    names = [d["name"] for d in districts]
    assert "Ward" in names and "Ward II" in names and len(set(names)) == len(names)


def test_validation_of_a_district_type():
    validate_district_type({"rings": [1, 2], "names": ["{dir} Ward"], "trades": {"cloth": 2}})
    for bad in ({"rings": []}, {"rings": [4]}, {"rings": [1], "names": ["{town} Ward"]},
                {"rings": [1], "trades": {"pottery": 1}}, {"rings": [1], "trades": {"cloth": -1}}):
        with pytest.raises(ValueError):
            validate_district_type(bad)


# --- the rules data ------------------------------------------------------------------

def test_every_business_type_has_a_trade_group(srd_loaded):
    entries = json.loads((DATA_DIR / "businesses.json").read_text(encoding="utf-8"))
    assert all(entry.get("trade_group") in TRADE_GROUPS for entry in entries)
    assert BusinessType.objects.filter(slug="tanners", nuisance=True).exists()
    assert tuple(TradeGroup.values) == TRADE_GROUPS


def test_the_district_types_are_valid(srd_loaded):
    types = DistrictType.objects.all()
    assert types.count() == 14
    for district_type in types:
        district_type.full_clean()
    assert DistrictType.objects.filter(racial=True).count() == 1
    assert DistrictType.objects.get(slug="docks").weight_rules.filter(requires_tag="water").exists()


def test_docks_need_water(srd_loaded):
    dry = district_catalog(PARAMETERS, full_tags(["plains"]))
    wet = district_catalog(PARAMETERS, full_tags(["river"]))
    assert dry["docks"]["weight"] == 0 and wet["docks"]["weight"] > 0


def test_a_city_of_two_million_is_planned_quickly(srd_loaded):
    catalog = district_catalog(PARAMETERS, full_tags(["river"]))
    start = time.perf_counter()
    _layout, districts = plan_districts(11, 2_000_000, catalog, full_tags(["river"]), PARAMETERS,
                                        {"human": 1_800_000, "dwarf": 200_000}, {})
    assert time.perf_counter() - start < 5
    assert len(districts) > 600
    assert sum(d["adults"] for d in districts) == 2_000_000


# --- stored districts and pages ------------------------------------------------------

@pytest.fixture
def town(srd_loaded, django_user_model):
    owner = django_user_model.objects.create_user(username="planner", password="a-long-test-password-1")
    settlement = Settlement.objects.create(owner=owner, name="Rivermouth", population=12_000, seed=5,
                                           tags=["river"], parameters={"segregation": 90})
    settlement.dominant_races.set(Race.objects.filter(slug="human"))
    return settlement


def test_districts_are_stored_and_remade_when_the_inputs_change(town):
    ensure_districts(town)
    first = list(town.districts.values_list("name", flat=True))
    assert len(first) == len(plan(town)[1]) >= 2
    assert town.layout["river"] is not None
    ensure_districts(town)  # nothing changed: kept
    assert list(town.districts.values_list("name", flat=True)) == first
    town.population = 30_000
    town.save()
    ensure_districts(town)
    assert town.districts.count() > len(first)
    assert sum(town.districts.values_list("adults", flat=True)) == 30_000


def test_a_village_has_no_districts(town):
    town.population = 800
    town.save()
    ensure_districts(town)
    assert not town.districts.exists()


def test_the_per_district_setting_counts(town):
    settings = RulesSettings.current()
    settings.inhabitants_per_district = 1_000
    settings.save()
    ensure_districts(town)
    assert town.districts.count() >= 10


def test_districts_in_use_are_protected(town):
    ensure_districts(town)
    district_type = town.districts.first().district_type
    assert town in settlements_using(district_type)


def test_the_district_pages(town, client):
    client.force_login(town.owner)
    page = client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    assert "Districts" in page and reverse("world:district_list", args=[town.pk]) in page
    listing = client.get(reverse("world:district_list", args=[town.pk]))
    assert listing.status_code == 200
    district = town.districts.last()
    assert district.name in listing.content.decode()
    detail = client.get(reverse("world:district_detail", args=[town.pk, district.number]))
    assert detail.status_code == 200 and district.district_type.name in detail.content.decode()
    assert client.get(reverse("world:district_detail", args=[town.pk, 999])).status_code == 404
    only = client.get(reverse("world:district_list", args=[town.pk]) + "?type=market").content.decode()
    assert "Showing" in only


def test_districts_of_someone_else_are_not_found(town, member_client):
    ensure_districts(town)
    assert member_client.get(reverse("world:district_list", args=[town.pk])).status_code == 404
    assert member_client.get(reverse("world:district_detail", args=[town.pk, 1])).status_code == 404


def test_the_rules_pages(member_client):
    assert "Docks" in member_client.get(reverse("rules:district_type_list")).content.decode()
    page = member_client.get(reverse("rules:district_type_detail", args=["docks"])).content.decode()
    assert "Shipyards" in page and "water" in page
    assert "Trade group" in member_client.get(reverse("rules:business_detail", args=["tanners"])).content.decode()


def test_generating_people_makes_the_districts_again(town):
    from world.generation import generate_people

    town.population = 1_200
    town.save()
    generate_people(town)
    assert town.districts.count() >= 2
    District.objects.filter(settlement=town).update(name="Renamed")
    ensure_districts(town)  # with people: kept as generated
    assert set(town.districts.values_list("name", flat=True)) == {"Renamed"}

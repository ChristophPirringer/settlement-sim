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
from world.models import District, Settlement, Street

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


# --- step 2: businesses in districts and streets -------------------------------------

from engine.districts import business_pull, place_businesses, street_names  # noqa: E402

TRADES = {"tanners": {"group": "cloth", "nuisance": True}, "jewelers": {"group": "luxury", "nuisance": False},
          "bakers": {"group": "food", "nuisance": False}, "fences": {"group": "crime", "nuisance": False}}
PLACE_CATALOG = {slug: dict(t, trades={"cloth": 3, "food": 1}) for slug, t in CATALOG.items()}


def _districts(rings, wealth=50):
    return [{"number": i + 1, "type": "craft", "ring": r, "angle": 90.0 * i, "wealth": wealth, "adults": 1_000}
            for i, r in enumerate(rings)]


def test_every_business_is_placed_reproducibly():
    districts = _districts([0, 1, 2, 2, 3])
    counts = {"tanners": 7, "jewelers": 4, "bakers": 30, "fences": 1}
    placed = place_businesses(3, districts, counts, TRADES, PLACE_CATALOG, {})
    assert placed == place_businesses(3, districts, counts, TRADES, PLACE_CATALOG, {})
    for slug, count in counts.items():
        assert sum(d.get(slug, 0) for d in placed) == count
    assert place_businesses(3, [], counts, TRADES, PLACE_CATALOG, {}) == []


def test_pulls_follow_rings_river_and_wealth():
    craft = PLACE_CATALOG["craft"]
    centre, outside = _districts([0, 3])
    assert business_pull(outside, craft, TRADES["tanners"], {}) > 30 * business_pull(centre, craft, TRADES["tanners"], {})
    down = dict(outside, angle=0.0)
    up = dict(outside, angle=180.0)
    river = {"river": 0.0}
    assert business_pull(down, craft, TRADES["tanners"], river) == 3 * business_pull(up, craft, TRADES["tanners"], river)
    rich, poor = dict(centre, wealth=90), dict(centre, wealth=10)
    assert business_pull(rich, craft, TRADES["jewelers"], {}) > business_pull(poor, craft, TRADES["jewelers"], {})
    assert business_pull(poor, craft, TRADES["fences"], {}) > business_pull(rich, craft, TRADES["fences"], {})
    # The type's weight for the trade group counts, and every district draws a little.
    assert business_pull(centre, craft, TRADES["bakers"], {}) < business_pull(centre, craft, TRADES["tanners"] | {"nuisance": False}, {})
    assert business_pull(centre, craft, {"group": "magic"}, {}) > 0


def test_trades_clump_more_with_low_development_and_guilds():
    districts = _districts([1] * 5 + [2] * 15)

    def top_share(development, guilds=()):
        shares = []
        for seed in range(30):
            placed = place_businesses(seed, districts, {"bakers": 60}, TRADES, PLACE_CATALOG, {}, development, guilds)
            shares.append(max(d.get("bakers", 0) for d in placed) / 60)
        return sum(shares) / len(shares)

    assert top_share(0) > top_share(100)
    assert top_share(50, {"bakers"}) > top_share(50)


def test_everyday_places_follow_the_people_and_inns_the_gates():
    """A district type that does not draw a trade group still has its
    taverns and theatres; travellers' places lie at the market and the gates."""
    districts = [dict(d, type=kind) for d, kind in zip(_districts([0, 1, 2, 3]), ("market", "castle", "craft", "craft"))]
    catalog = {"market": {"trades": {"lodging": 2}}, "castle": {"trades": {}}, "craft": {"trades": {"cloth": 3}}}
    tavern = {"group": "lodging", "placement": "neighbourhood"}
    inn = {"group": "lodging", "placement": "travellers"}
    quarter = {"group": "lodging"}
    castle, centre, outside = districts[1], districts[0], districts[3]
    assert business_pull(castle, catalog["castle"], tavern, {}) > 0.4 * business_pull(centre, catalog["market"], tavern, {})
    assert business_pull(castle, catalog["castle"], quarter, {}) < 0.1 * business_pull(centre, catalog["market"], quarter, {})
    assert business_pull(outside, catalog["craft"], inn, {}) > business_pull(castle, catalog["castle"], inn, {})
    trades = {"taverns": tavern, "quarter-taverns": quarter}
    empty = {"taverns": 0, "quarter-taverns": 0}
    for seed in range(20):
        placed = place_businesses(seed, districts, {"taverns": 40, "quarter-taverns": 40}, trades, catalog, {})
        for slug in empty:
            empty[slug] += sum(d.get(slug, 0) == 0 for d in placed)
    assert empty["taverns"] == 0 and empty["quarter-taverns"] > 20


def test_standing_follows_the_wealth_of_the_district():
    from engine.rng import make_rng
    from engine.stock import business_standing

    poor = [business_standing(make_rng(1, "s", i), 15, 0) for i in range(200)]
    rich = [business_standing(make_rng(1, "s", i), 90, 0) for i in range(200)]
    assert sum(poor) / 200 < -0.8 and sum(rich) / 200 > 0.8
    assert set(poor) | set(rich) <= {-2, -1, 0, 1, 2} and 2 in rich and -2 in poor


def test_streets_need_a_few_businesses_and_have_unique_names():
    districts = _districts([1, 2, 2])
    placed = [{"bakers": 5, "tanners": 2}, {"bakers": 3}, {"bakers": 18, "fences": 4}]
    trades = {"bakers": {"street": "Bread", "group": "food"}, "tanners": {"street": "Tanner", "group": "cloth"},
              "fences": {"street": "", "group": "crime"}}
    streets = street_names(1, districts, placed, trades, 3)
    assert set(streets) == {(0, "bakers"), (1, "bakers"), (2, "bakers")}  # tanners too few, fences no word
    assert len({name for name, _on in streets.values()}) == 3
    # Not every baker lies on the street, but at least two do.
    assert all(2 <= on <= placed[i]["bakers"] for (i, _slug), (_name, on) in streets.items())
    many = street_names(1, _districts([2] * 200), [{"bakers": 3}] * 200, trades, 3)
    assert len({name for name, _on in many.values()}) == 200


def test_street_names_vary():
    from engine.districts import STREET_GATHER, is_agent, street_candidates, street_members

    rng = random.Random(1)
    names = street_candidates(rng, "Tailor", "cloth")
    assert len(names) >= 12
    assert any("Tailors'" in name for name in names)  # Tailors' Row
    assert any("Tailor" not in name for name in names)  # Needle Lane, Crooked Lane, Swan Alley
    assert is_agent("Cordwainer") and is_agent("Smith") and not is_agent("Bread")
    assert not any("Breads" in name for name in street_candidates(rng, "Bread", "food"))
    members = [street_members(random.Random(seed), 18) for seed in range(50)]
    assert min(members) >= 2 and max(members) < 18 and 8 < sum(members) / 50 < 15
    # Taverns and inns serve the whole district: only a few on their street.
    for placement in ("neighbourhood", "travellers"):
        gathered = [street_members(random.Random(seed), 18, placement) for seed in range(50)]
        assert 2 <= min(gathered) and max(gathered) == STREET_GATHER


def test_stored_districts_hold_the_settlements_businesses_and_streets(town):
    from world.districts import business_type_counts

    ensure_districts(town)
    counts = business_type_counts(town)
    stored = {}
    for business in town.districts.values_list("businesses", flat=True):
        for slug, n in business.items():
            stored[slug] = stored.get(slug, 0) + n
    assert stored == counts
    street = Street.objects.filter(district__settlement=town).select_related("district", "business_type").first()
    assert street is not None
    assert 2 <= street.count <= street.district.businesses[street.business_type.slug]
    assert street.district.businesses[street.business_type.slug] >= 3


def test_generated_businesses_lie_in_their_districts(town):
    from world.generation import generate_people

    town.population = 2_500
    town.save()
    generate_people(town)
    businesses = list(town.businesses.select_related("district", "street", "business_type"))
    assert businesses and all(b.district is not None for b in businesses)
    per_district, on_street = {}, {}
    for business in businesses:
        key = (business.district.number, business.business_type.slug)
        per_district[key] = per_district.get(key, 0) + 1
        if business.street:
            assert business.street.district_id == business.district_id
            assert business.street.business_type_id == business.business_type_id
            on_street[business.street_id] = on_street.get(business.street_id, 0) + 1
    for street in Street.objects.filter(district__settlement=town):
        assert on_street.get(street.pk, 0) == street.count
    for district in town.districts.all():
        for slug, count in district.businesses.items():
            assert per_district.get((district.number, slug), 0) == count


def test_the_pages_show_businesses_and_streets(town, client):
    from world.generation import generate_people

    town.population = 2_500
    town.save()
    generate_people(town)
    client.force_login(town.owner)
    business = town.businesses.exclude(street=None).select_related("district", "street").first()
    page = client.get(reverse("world:district_detail", args=[town.pk, business.district.number])).content.decode()
    assert business.street.name in page and "?district=" in page
    listing = client.get(reverse("world:business_list", args=[town.pk])
                         + f"?district={business.district.number}").content.decode()
    assert "Showing" in listing and business.district.name in listing
    detail = client.get(reverse("world:business_detail", args=[town.pk, business.pk])).content.decode()
    assert business.street.name in detail
    assert client.get(reverse("world:business_list", args=[town.pk]) + "?district=x").status_code == 200


def test_the_owners_layout_choices():
    tags = full_tags([])
    walled = [plan_districts(s, 30_000, CATALOG, tags, PARAMETERS, options={"walls": "walled"})[0]["walled"]
              for s in range(8)]
    assert all(walled)
    assert not any(plan_districts(s, 30_000, CATALOG, tags, PARAMETERS, options={"walls": "open"})[0]["walled"]
                   for s in range(8))
    for seed in range(8):
        _layout, districts = plan_districts(seed, 30_000, CATALOG, tags, PARAMETERS, options={"castle": "yes"})
        assert sum(d["type"] == "castle" for d in districts) == 1
        _layout, districts = plan_districts(seed, 30_000, CATALOG, tags, PARAMETERS, options={"castle": "no"})
        assert not any(d["type"] == "castle" for d in districts)
        _layout, districts = plan_districts(seed, 30_000, CATALOG, tags, PARAMETERS,
                                            options={"walls": "walled", "outside": "none"})
        assert not any(d["ring"] == OUTSIDE for d in districts)
    layout, many = plan_districts(3, 30_000, CATALOG, tags, PARAMETERS,
                                  options={"walls": "walled", "outside": "many", "gates": "many"})
    assert layout["gates"] == "many"
    _layout, usual = plan_districts(3, 30_000, CATALOG, tags, PARAMETERS, options={"walls": "walled"})
    assert sum(d["ring"] == OUTSIDE for d in many) > sum(d["ring"] == OUTSIDE for d in usual)


@pytest.mark.django_db
def test_layout_choices_on_the_form_and_the_map(client, django_user_model):
    from world.townmap import ensure_map

    user = django_user_model.objects.create_user("planner", password="pw-12345678")
    client.force_login(user)
    human = Race.objects.get(slug="human")
    data = {"name": "Gatesby", "population": 12000, "seed": 4, "dominant_races": [human.pk],
            "tags_climate": "temperate", "layout_walls": "walled", "layout_gates": "few", "layout_castle": ""}
    data.update({f"param_{name}": 50 for name in PARAMETERS})
    client.post(reverse("world:settlement_create"), data)
    town = Settlement.objects.get(owner=user, name="Gatesby")
    assert town.layout_options == {"walls": "walled", "gates": "few"}
    assert ensure_map(town)["wall"]
    page = client.get(reverse("world:settlement_edit", args=[town.pk])).content.decode()
    assert 'value="walled" selected' in page or 'value="walled" checked' in page

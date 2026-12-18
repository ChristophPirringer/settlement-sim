"""The town map (map step 5): engine/townmap.py and the map page."""
import json

import pytest
from django.urls import reverse

from engine.townmap import BLOCK_LIMIT, build_map, cell_counts

LAYOUT = {"walled": True, "water_side": None, "river": None, "island": False}
DISTRICTS = [
    {"number": 1, "ring": 0, "angle": 0, "adults": 1500, "wealth": 60},
    {"number": 2, "ring": 1, "angle": 30, "adults": 3000, "wealth": 40},
    {"number": 3, "ring": 1, "angle": 200, "adults": 3000, "wealth": 70},
    {"number": 4, "ring": 2, "angle": 100, "adults": 3000, "wealth": 30},
    {"number": 5, "ring": 3, "angle": 250, "adults": 2000, "wealth": 20},
]


def _connected(cells, members):
    """Whether the cells (indexes) touch each other edge to edge as one area."""
    edges = {}
    for c in members:
        poly = cells[c]["v"]
        for a, b in zip(poly, poly[1:] + poly[:1]):
            edges.setdefault((min(a, b), max(a, b)), []).append(c)
    links = {c: set() for c in members}
    for owners in edges.values():
        for a in owners:
            links[a].update(owners)
    seen, todo = set(), [members[0]]
    while todo:
        c = todo.pop()
        if c not in seen:
            seen.add(c)
            todo.extend(links[c] - seen)
    return len(seen) == len(members)


def test_the_map_is_reproducible_and_every_district_has_its_cells():
    first = build_map(5, DISTRICTS, LAYOUT, [(2, "smiths")])
    assert first == build_map(5, DISTRICTS, LAYOUT, [(2, "smiths")])
    assert first != build_map(6, DISTRICTS, LAYOUT, [(2, "smiths")])
    counts = cell_counts(DISTRICTS, 0)
    town = [c for c in first["cells"] if c["k"] in ("town", "plaza")]
    for seed in range(20):  # each district is one area of about its share
        data = build_map(seed, DISTRICTS, LAYOUT)
        for number, count in counts.items():
            members = [i for i, c in enumerate(data["cells"]) if c["d"] == number]
            assert len(members) >= count / 2, (seed, number)
            assert _connected(data["cells"], members), (seed, number)
    assert sum(1 for c in first["cells"] if c["k"] == "plaza") >= 1
    assert all("b" in c for c in town if c["k"] == "town")
    assert set(first["labels"]) == {1, 2, 3, 4, 5}


def test_walls_gates_and_roads():
    data = build_map(5, DISTRICTS, LAYOUT)
    wall = data["wall"]
    assert wall and len(wall["loop"]) > 6 and len(wall["gates"]) >= 2 and wall["towers"]
    plaza = {v for c in data["cells"] if c["k"] == "plaza" for v in c["v"]}
    assert data["roads"] and all(road[0] in wall["gates"] and road[-1] in plaza for road in data["roads"])
    assert data["country_roads"]
    # The outside ring lies beyond the wall: no wall edge between two of its cells.
    open_town = build_map(5, DISTRICTS, {**LAYOUT, "walled": False})
    assert open_town["wall"] is None and open_town["entries"] and open_town["roads"]


def test_water_river_and_bridges():
    coast = build_map(5, DISTRICTS, {**LAYOUT, "water_side": 90.0})
    water = [c for c in coast["cells"] if c["k"] == "water"]
    assert water and all(c["d"] is None for c in water)
    island = build_map(5, DISTRICTS, {**LAYOUT, "island": True})
    assert sum(c["k"] == "water" for c in island["cells"]) > len(water)
    river = build_map(5, DISTRICTS, {**LAYOUT, "river": 20.0})
    assert river["river"]["points"] and river["bridges"]


def test_trade_streets_lie_in_their_district():
    data = build_map(5, DISTRICTS, LAYOUT, [(2, "smiths"), (2, "tanners"), (4, "bakers")])
    assert [(s["d"], s["trade"]) for s in data["streets"]] == [(2, "smiths"), (2, "tanners"), (4, "bakers")]
    assert all(len(s["points"]) == 2 for s in data["streets"])


def test_a_village_and_a_large_city():
    village = build_map(1, [], {"walled": False}, population=700)
    assert sum(c["k"] in ("town", "plaza") for c in village["cells"]) >= cell_counts([], 700)[None]
    assert all(c["d"] is None for c in village["cells"]) and not village["labels"]
    many = [{"number": i + 1, "ring": 0 if i == 0 else 1 + i % 2, "angle": (i * 37) % 360,
             "adults": 3600, "wealth": 50} for i in range(130)]
    big = build_map(2, many, LAYOUT)
    town = [c for c in big["cells"] if c["k"] == "town"]
    assert len(town) > BLOCK_LIMIT and not any("b" in c for c in town)  # cells only


# --- the page -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Mapford", 2500, 8, parameters={"segregation": 80})


@pytest.mark.django_db
def test_the_map_page(town, client):
    client.force_login(town.owner)
    detail = client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    assert reverse("world:town_map", args=[town.pk]) in detail
    response = client.get(reverse("world:town_map", args=[town.pk]))
    page = response.content.decode()
    assert response.status_code == 200 and '<svg' in page and "watabou" in page
    district = town.districts.first()
    assert district.name in page and f'data-d="{district.number}"' in page
    info = response.context["info"]
    assert info[district.number]["races"] and info[district.number]["adults"] == district.adults
    assert json.loads(page.split('id="map-info" type="application/json">')[1].split("</script>")[0])


@pytest.mark.django_db
def test_the_map_is_stored_and_follows_the_districts(town, client):
    from world.models import Settlement

    client.force_login(town.owner)
    client.get(reverse("world:town_map", args=[town.pk]))
    town.refresh_from_db()
    stored, fingerprint = town.map_data, town.map_fingerprint
    assert stored and fingerprint
    # A rename changes the label, not the drawing.
    district = town.districts.first()
    district.name, district.edited = "Gallows Hill", True
    district.save()
    page = client.get(reverse("world:town_map", args=[town.pk])).content.decode()
    assert "Gallows Hill" in page
    assert Settlement.objects.get(pk=town.pk).map_fingerprint == fingerprint
    # Made again when the districts it was drawn for are no longer those.
    Settlement.objects.filter(pk=town.pk).update(map_fingerprint="old", map_data={})
    client.get(reverse("world:town_map", args=[town.pk]))
    again = Settlement.objects.get(pk=town.pk)
    assert again.map_fingerprint == fingerprint and again.map_data == stored


@pytest.mark.django_db
def test_a_village_map_and_someone_elses(make_town, client, django_user_model):
    village = make_town("Mapham", 300, 2, generate=False)
    client.force_login(village.owner)
    page = client.get(reverse("world:town_map", args=[village.pk]))
    assert page.status_code == 200 and "<svg" in page.content.decode()
    stranger = django_user_model.objects.create_user(username="stranger", password="a-long-test-password-1")
    client.force_login(stranger)
    assert client.get(reverse("world:town_map", args=[village.pk])).status_code == 404


# --- step 6: buildings and homes ----------------------------------------------------------

import math  # noqa: E402

from engine.townmap import LODGING_APART, assign_homes, lot_targets  # noqa: E402


def test_lots_follow_the_districts_needs():
    without = build_map(5, DISTRICTS, LAYOUT)
    assert without["lots"] == []
    districts = [dict(d, businesses=50) for d in DISTRICTS]
    data = build_map(5, districts, LAYOUT, lots=True)
    targets = lot_targets(districts, 0)
    for number, target in targets.items():
        count = sum(1 for lot in data["lots"] if lot["d"] == number)
        assert 0.7 * target <= count <= 1.3 * target, (number, count, target)
    assert all("r" in lot and lot["a"] > 0 for lot in data["lots"])


def _square_lots(n, district=1):
    return [{"d": district, "q": [i, 0, i + 1, 0, i + 1, 1, i, 1], "a": 1.0 + i / 100, "r": float(i)}
            for i in range(n)]


def test_homes_shops_on_their_street_owners_above_the_shop():
    lots = _square_lots(10)
    businesses = [{"id": 1, "d": 1, "street": [[8.5, -1], [8.5, 2]]}, {"id": 2, "d": 1, "street": None}]
    households = [{"id": 10, "d": 1, "wealth": 5.0, "business": 1},
                  {"id": 11, "d": 1, "wealth": 900.0, "business": None},
                  {"id": 12, "d": 1, "wealth": 1.0, "business": None}]
    homes = assign_homes(1, lots, businesses, households)
    where = {h: i for i, home in homes.items() for h in home["h"]}
    shop = {home["b"]: i for i, home in homes.items() if home["b"]}
    assert shop[1] == 8  # on its street
    assert shop[2] != shop[1] and lots[shop[2]]["r"] < 5  # near the road
    assert where[10] == shop[1]  # the owner lives above the shop
    assert lots[where[11]]["a"] > lots[where[12]]["a"]  # the rich in the larger house


def _middle(lot):
    return sum(lot["q"][0::2]) / 4, sum(lot["q"][1::2]) / 4


def _mean(values):
    values = list(values)
    return sum(values) / len(values)


def test_businesses_spread_through_the_district_as_their_trade_leans():
    districts = [dict(d, businesses=60) for d in DISTRICTS]
    data = build_map(5, districts, {**LAYOUT, "water_side": 200.0}, lots=True, population=12500)
    lots = data["lots"]
    # The district by the water (3 lies towards 200 degrees).
    mine = [i for i, lot in enumerate(lots) if lot["d"] == 3]
    assert all("w" in lots[i] and "e" in lots[i] and "s" in lots[i] for i in mine)
    kinds = ([("smiths", {"placement": "quarter", "group": "metal"})] * 40
             + [("taverns", {"placement": "neighbourhood", "group": "lodging"})] * 10
             + [("inns", {"placement": "travellers", "group": "lodging"})] * 4
             + [("shipyards", {"placement": "quarter", "group": "maritime"})] * 8
             + [("tanners", {"placement": "quarter", "group": "cloth", "nuisance": True})] * 8)
    businesses = [{"id": k + 1, "d": 3, "type": kind, "street": None, **info} for k, (kind, info) in enumerate(kinds)]
    homes = assign_homes(1, lots, businesses, [])
    where = {home["b"]: i for i, home in homes.items() if home["b"]}
    assert len(set(where.values())) == len(businesses)  # one building each

    def spread(indexes):
        xs, ys = zip(*(_middle(lots[i]) for i in indexes))
        return math.hypot(max(xs) - min(xs), max(ys) - min(ys))

    def placed(kind):
        return [where[b["id"]] for b in businesses if b["type"] == kind]

    # Not in a heap or two: the smiths reach across most of the district.
    assert spread(placed("smiths")) > 0.6 * spread(mine)
    # Taverns and inns keep far apart.
    lodging = placed("taverns") + placed("inns")
    nearest = [min(math.dist(_middle(lots[i]), _middle(lots[j])) for j in lodging if j != i) for i in lodging]
    assert sorted(nearest)[len(nearest) // 2] > 0.7 * LODGING_APART
    # Shipyards by the water, tanners at the town's edge, smiths near a busy lane.
    assert _mean(lots[i]["w"] for i in placed("shipyards")) < 0.6 * _mean(lots[i]["w"] for i in mine)
    assert _mean(lots[i]["e"] for i in placed("tanners")) < 0.7 * _mean(lots[i]["e"] for i in mine)
    assert _mean(lots[i]["s"] for i in placed("smiths")) < _mean(lots[i]["s"] for i in mine)
    # The same every time.
    assert assign_homes(1, lots, businesses, []) == homes


def test_a_trade_street_lies_where_its_trade_leans():
    trades = {"shipyards": {"placement": "quarter", "group": "maritime"},
              "tanners": {"placement": "quarter", "group": "cloth", "nuisance": True}}
    nearer = {"shipyards": [], "tanners": []}
    for seed in range(1, 7):
        data = build_map(seed, DISTRICTS, {**LAYOUT, "water_side": 200.0}, [(3, "shipyards"), (4, "tanners")],
                         lots=True, population=12500, trades=trades)
        for street in data["streets"]:
            key = "w" if street["trade"] == "shipyards" else "e"
            mine = [lot for lot in data["lots"] if lot["d"] == street["d"]]
            x, y = (sum(p[0] for p in street["points"]) / 2, sum(p[1] for p in street["points"]) / 2)
            by_street = min(mine, key=lambda lot: math.dist(_middle(lot), (x, y)))
            nearer[street["trade"]].append(by_street[key] < _mean(lot[key] for lot in mine))
    assert sum(nearer["shipyards"]) >= 5 and sum(nearer["tanners"]) >= 5


def test_the_poorest_share_when_lots_run_short():
    lots = _square_lots(4)
    households = [{"id": i, "d": 1, "wealth": float(i), "business": None} for i in range(6)]
    homes = assign_homes(1, lots, [], households)
    sizes = sorted(len(home["h"]) for home in homes.values())
    assert sum(sizes) == 6 and max(sizes) == 2
    shared = [home["h"] for home in homes.values() if len(home["h"]) == 2]
    assert all(max(h) < 4 for h in shared)  # the poorest share


@pytest.mark.django_db
def test_buildings_on_the_map_page(town, client):
    from world.models import Person, Settlement

    client.force_login(town.owner)
    page = client.get(reverse("world:town_map", args=[town.pk])).content.decode()
    assert 'class="map-building is-home"' in page and 'class="map-building is-shop"' in page
    town.refresh_from_db()
    homes = town.homes_data["lots"]
    placed = {h for home in homes.values() for h in home["h"]}
    assert placed == set(town.people.values_list("household", flat=True))
    assert {home["b"] for home in homes.values() if home["b"]} == set(town.businesses.values_list("pk", flat=True))
    index = next(i for i, home in homes.items() if home["h"])
    info = client.get(reverse("world:map_building", args=[town.pk, int(index)])).json()
    assert info["households"] and info["district"]
    assert info["description"].count(".") >= 3 and "feet" in info["description"]
    assert client.get(reverse("world:map_building", args=[town.pk, 99999])).status_code == 404
    # Moving a household moves it on the map too.
    person = town.people.exclude(district=None).first()
    target = town.districts.exclude(pk=person.district_id).first()
    client.post(reverse("world:household_move", args=[town.pk, person.number]), {"district": target.pk})
    client.get(reverse("world:town_map", args=[town.pk]))
    data = Settlement.objects.get(pk=town.pk)
    lot = next(int(i) for i, home in data.homes_data["lots"].items() if person.household in home["h"])
    assert data.map_data["lots"][lot]["d"] == target.number
    assert Person.objects.get(pk=person.pk).district == target


def test_the_market_square_ringed_by_houses_and_few_open_spaces():
    from engine.townmap import MARKET_AREA, _area
    from engine.townplots import MARKETS

    districts = [dict(d, businesses=50, type=kind) for d, kind in zip(DISTRICTS, ("market", "craft", "patrician", "slums", "suburb"))]
    data = build_map(5, districts, LAYOUT, population=6000, lots=True)
    plaza = next(cell for cell in data["cells"] if cell["k"] == "plaza")
    assert plaza.get("b")  # blocks round the square
    want = MARKET_AREA[0] + MARKET_AREA[1] * (6000 / 1000) ** 0.5
    assert abs(_area([tuple(p) for p in data["market"]["p"]]) - want) < 0.01 * want
    assert data["market"]["stalls"] and data["market"]["well"]
    blocks = sum(len(cell.get("b", ())) for cell in data["cells"])
    assert sum(1 for space in data["spaces"] if space["k"] != "garden") <= 0.12 * blocks
    for number, kind in ((1, "market"), (2, "craft"), (3, "patrician")):
        markets = sum(1 for space in data["spaces"] if space["d"] == number and space["k"] == "market")
        assert markets <= MARKETS.get(kind, 0)


def test_building_descriptions_follow_the_facts():
    from engine.house_descriptions import describe

    facts = {"kind": "home", "tier": 2, "width": 9, "depth": 8, "ground": "kitchen", "district_type": "craft",
             "district_wealth": 50, "population": 3000, "tags": {"temperate"}, "resources": {},
             "business": None, "households": [{"family": "Miller", "size": 4, "children": 2,
                                                "races": ["human"], "deity": None}]}
    text = describe(1, 7, facts)
    assert text == describe(1, 7, facts) and text != describe(2, 7, facts)
    assert "some 30 by 25 feet" in text
    desert = [describe(1, i, dict(facts, tags={"arid", "desert"})) for i in range(20)]
    assert all("mud-brick" in t or "flat" in t or "timber" in t for t in desert)
    assert sum("mud-brick" in t for t in desert) >= 10
    assert "rock-hewn" in describe(1, 3, dict(facts, tags={"underground"}))
    bees = [describe(1, i, dict(facts, tier=1, ground="yard", resources={"bees": 2})) for i in range(10)]
    assert all("bee skeps" in t for t in bees)
    shop = dict(facts, kind="shop", business={"name": "", "group": "metal"})
    assert "sign" not in describe(1, 4, shop)
    assert "\u201cThe Anvil\u201d" in describe(1, 4, dict(shop, business={"name": "The Anvil", "group": "metal"}))
    tenement = describe(1, 5, dict(facts, kind="tenement", households=facts["households"] * 3))
    assert "3 households" in tenement and "tenement" in tenement
    assert "feet" not in describe(1, 6, dict(facts, kind="empty"))


def test_open_places_get_names_and_fitting_landmarks():
    from engine.landmarks import LANDMARKS, _allowed, plan_places

    square = [(0, 0), (3, 0), (3, 3), (0, 3)]
    town = {"population": 5000, "tags": {"temperate", "war-torn"}, "resources": {"sea-fish": 2, "bees": 1},
            "races": ["human", "dwarf"], "deities": {"Moradin": 5}, "families": ["Ashford", "Brook"]}
    places = [{"kind": kind, "poly": square, "well": [1.5, 1.5], "district_type": dtype, "wealth": wealth,
               "race": None, "race_name": None}
              for kind, dtype, wealth in (("main", "market", 60), ("square", "slums", 10), ("park", "patrician", 90),
                                          ("garden", "craft", 30), ("green", "craft", 40))]
    result = plan_places(3, places, town)
    assert result == plan_places(3, places, town)
    assert len({p["name"] for p in result}) == len(result)
    assert all(p["text"] and p["landmarks"] for p in result)
    keys = {lm["key"] for p in result for lm in p["landmarks"]}
    every = [lm for seed in range(30) for p in plan_places(seed, places, town) for lm in p["landmarks"]]
    fits = {e["key"] for e in LANDMARKS if _allowed(e, "main", places[0], town)}
    mains = {lm["key"] for seed in range(30) for lm in plan_places(seed, places, town)[0]["landmarks"]}
    assert mains <= fits and "fish-stones" in mains
    assert "maze" not in fits and "cistern" not in fits      # a park's maze; a dry land's cistern
    for seed in range(30):
        placed = [lm for p in plan_places(seed, places, town) for lm in p["landmarks"]]
        assert len({lm["key"] for lm in placed}) == len(placed)      # each landmark once in a town
        assert len({lm["name"] for lm in placed}) == len(placed)
    assert not any(lm["key"] in ("maze", "bowling") for seed in range(30)
                   for lm in plan_places(seed, places, town)[1]["landmarks"])  # no hedge maze in the slums
    assert any("Moradin" in lm["text"] for lm in every)
    assert all(0 < lm["x"] < 3 and 0 < lm["y"] < 3 for lm in every)
    assert keys


@pytest.mark.django_db
def test_places_downloads_and_districts_on_the_pages(town, client):
    client.force_login(town.owner)
    page = client.get(reverse("world:town_map", args=[town.pk])).content.decode()
    assert 'data-download="png"' in page and 'data-download="pdf"' in page
    assert 'class="map-space" data-s=' in page and 'class="map-landmark"' in page
    assert 'id="map-places"' in page
    detail = client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    first = town.districts.order_by("number").first()
    assert reverse("world:district_detail", args=[town.pk, first.number]) in detail
    assert f'href="{reverse("world:district_list", args=[town.pk])}">Districts</a>' not in detail


def test_houses_are_one_outline_of_rectangles_of_a_usable_size():
    import math

    from engine.townplots import MIN_PART, _area, house_shape

    districts = [dict(d, businesses=50) for d in DISTRICTS]
    data = build_map(5, districts, LAYOUT, lots=True, population=12500)
    winged = 0
    for i, lot in enumerate(data["lots"][:1500]):
        for tier, kind in ((4, "home"), (3, "home"), (2, "home"), (3, "shop")):
            shape = house_shape(lot, tier, kind, i, 5)
            outline, parts = shape["outline"], shape["parts"]
            # One shape, exactly the rectangles together, no line inside it.
            assert abs(_area(outline) - sum(_area(p) for p in parts)) < 1e-6
            assert len(outline) <= 4 + 2 * len(parts[1:]) + 2 * (len(parts) == 3)
            for wing in parts[1:]:
                winged += 1
                sides = [math.dist(wing[0], wing[1]), math.dist(wing[1], wing[2])]
                assert min(sides) >= MIN_PART - 1e-6
            if len(parts) == 3:  # a U: the yard between the wings
                assert math.dist(parts[1][1], parts[2][0]) >= MIN_PART - 1e-6
            for a, b, c in zip(outline, outline[1:] + outline[:1], outline[2:] + outline[:2]):
                u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
                cos = (u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v))
                assert abs(cos) < 1e-6  # right angles only, no point in the middle of a side
    assert winged > 100


def test_seats_of_power_get_a_large_building_of_their_own():
    from engine.townplots import _fits, _overlap

    districts = [dict(d, businesses=50) for d in DISTRICTS]
    districts[0]["seats"] = ["town-halls-and-chanceries", "courts-of-law", "trading-houses"]
    districts[1]["seats"] = ["garrisons"]
    data = build_map(5, districts, LAYOUT, lots=True, population=12500)
    seats = [(i, lot) for i, lot in enumerate(data["lots"]) if lot.get("seat")]
    assert sorted(lot["seat"] for _i, lot in seats) == sorted(districts[0]["seats"] + districts[1]["seats"])
    ordinary = sorted(lot["a"] for lot in data["lots"] if not lot.get("seat"))
    median = ordinary[len(ordinary) // 2]
    for i, lot in seats:
        assert lot["a"] > 4 * median  # far larger than a house
        rect = list(zip(lot["q"][0::2], lot["q"][1::2]))
        assert not any(_overlap(rect, list(zip(o["q"][0::2], o["q"][1::2])))
                       for j, o in enumerate(data["lots"]) if j != i)
    # The seat's building goes to a business of its type, not to a household.
    lots = [lot for _i, lot in seats if lot["d"] == 1]
    index = data["lots"].index(lots[0])
    businesses = [{"id": 7, "d": 1, "type": "bakeries", "street": None},
                  {"id": 8, "d": 1, "type": lots[0]["seat"], "street": None}]
    homes = assign_homes(1, data["lots"], businesses, [{"id": 1, "d": 1, "wealth": 9e9, "business": None}])
    assert homes[index]["b"] == 8
    assert all(not homes.get(data["lots"].index(lot), {}).get("h") for lot in lots)


@pytest.mark.django_db
def test_seats_on_the_map_page(town, client):
    client.force_login(town.owner)
    page = client.get(reverse("world:town_map", args=[town.pk])).content.decode()
    town.refresh_from_db()
    seats = [i for i, lot in enumerate(town.map_data["lots"]) if lot.get("seat")]
    if not seats:
        pytest.skip("this town has no seats of power")
    assert "Seats of power" in page and 'class="map-label map-seat-number"' in page
    info = client.get(reverse("world:map_building", args=[town.pk, seats[0]])).json()
    assert info["seat"]["n"] >= 1 and info["description"]

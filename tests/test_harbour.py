"""The harbour: engine/harbour.py, on the town map, and its officials."""
import math

import pytest
from django.urls import reverse

from engine.harbour import PIER_GAP, RIVER_REACH, ROW, describe, ensure_row, plan
from engine.harbour import row as row_of
from engine.parameters import full_tags
from engine.townmap import build_map
from engine.townmap import _distance_to_line, _segment_distances
from world.models import MarkKind
from world.townmap import ensure_homes, ensure_map, harbour_businesses, harbour_index, harbour_place

DOCKS = 3
WET = [({"coastal"}, "sea"), ({"river"}, "river"), ({"lake"}, "lake"), ({"island", "coastal"}, "sea"),
       ({"delta", "port"}, "sea")]


def _map(seed, tags, trades=8, only=False, **options):
    side = (seed * 47) % 360
    layout = {"walled": seed % 2 == 0, "water_side": None, "river": None, "island": "island" in tags,
              "harbour": plan(tags, trades)}
    if tags & {"coastal", "lake", "delta"} and "island" not in tags:
        layout["water_side"] = side
    if tags & {"river", "delta"}:
        layout["river"] = (side + 100) % 360
    districts = [{"number": n, "ring": ring, "angle": side if n == DOCKS else angle, "adults": 1200, "wealth": 50,
                  "waterfront": n == DOCKS}
                 for n, ring, angle in ((1, 0, 0), (2, 1, 40), (3, 2, 0), (4, 1, 220), (5, 2, 160), (6, 2, 280))]
    return build_map(seed, districts, {**layout, **options}, population=7200, harbour_only=only)


def _in(poly, x, y):
    crosses = [(x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1])]
    return min(crosses) >= -1e-3 or max(crosses) <= 1e-3


def test_kind_and_size_follow_the_water():
    size = {name: plan({name}, 5)["size"] for name in ("coastal", "river", "lake", "delta")}
    assert size["coastal"] == size["delta"] > size["river"] > size["lake"]
    for tag in ("coastal", "river", "lake"):
        assert plan({tag, "port"}, 5)["size"] == plan({tag}, 5)["size"] + 1
        assert plan({tag}, 0)["piers"] < plan({tag}, 40)["piers"]
    assert plan({"oasis", "water"}, 5) is None and plan({"port", "water"}, 5) is None and plan(set(), 5) is None
    # The rules' tag says the same.
    assert "harbour" in full_tags({"river"}) and "harbour" in full_tags({"island"})
    assert "harbour" not in full_tags({"oasis"}) and "harbour" not in full_tags({"port"})


@pytest.mark.parametrize("tags,kind", WET)
def test_the_harbour_lies_in_the_water_at_the_town(tags, kind):
    for seed in range(8):
        data = _map(seed, tags)
        harbour = data["harbour"]
        assert harbour and harbour["kind"] == kind, seed
        assert harbour["n"] == len(harbour["piers"]) >= 1
        points = data["vertices"]
        water = [[points[v] for v in c["v"]] for c in data["cells"] if c["k"] == "water"]
        town = [[points[v] for v in c["v"]] for c in data["cells"] if c["k"] in ("town", "plaza")]
        tips = [pier[1] for pier in harbour["piers"]]
        river = data["river"]
        if kind == "river":
            half = river["width"] / 2
            for a, b in harbour["piers"]:   # in the river, short of the far bank
                assert _distance_to_line(*b, river["points"]) < half
                assert math.dist(a, b) < river["width"] * (RIVER_REACH + 0.05)
        else:
            assert all(any(_in(cell, *tip) for cell in water) for tip in tips), seed
            if river:   # not across the river's mouth
                assert min(_distance_to_line(*p, river["points"]) for p in harbour["quay"] + tips) > river["width"] / 2
        # On the town's own shore: a step inland from the quay's middle is town.
        x, y = harbour["line"][len(harbour["line"]) // 2]
        assert any(_in(cell, x + dx, y + dy) for cell in town for dx in (-1, 0, 1) for dy in (-1, 0, 1)), seed
        # One bounded stretch, with room between the piers.
        assert max(math.dist(p, q) for p in harbour["line"] for q in harbour["line"]) < 2 * data["town_radius"]
        feet = [pier[0] for pier in harbour["piers"]]
        assert all(math.dist(a, b) > PIER_GAP * 0.7 for a, b in zip(feet, feet[1:])), seed


def test_a_river_harbour_keeps_off_the_bridges():
    crossed = 0
    for seed in range(12):
        data = _map(seed, {"river"})
        width = data["river"]["width"] * 0.9
        for x, y, angle in data["bridges"]:
            crossed += 1
            dx, dy = math.cos(math.radians(angle)) * width, math.sin(math.radians(angle)) * width
            quay = [tuple(p) for p in data["harbour"]["quay"]]
            assert min(_segment_distances(quay, [((x - dx, y - dy), (x + dx, y + dy))])) > 0.7, seed
    assert crossed


def test_the_road_to_the_harbour_stays_dry():
    roads = 0
    for seed in range(16):
        data = _map(seed, {"river"})
        points = [data["vertices"][v] for v in data["harbour"]["road"] or ()]
        roads += bool(points)
        middles = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(points, points[1:])]
        assert all(_distance_to_line(*p, data["river"]["points"]) > data["river"]["width"] / 2
                   for p in points + middles), seed
    assert roads


def test_ships_can_pass_between_the_piers_and_the_breakwater():
    for seed in range(12):
        harbour = _map(seed, {"coastal", "port"})["harbour"]
        arms = [(tuple(a), tuple(b)) for arm in harbour["breakwater"] for a, b in zip(arm, arm[1:])]
        assert min(_segment_distances([tuple(pier[1]) for pier in harbour["piers"]], arms)) > 0.6, seed


def test_only_large_sea_harbours_have_a_breakwater():
    assert all(_map(seed, {"coastal"})["harbour"]["breakwater"] for seed in range(4))
    assert not _map(1, {"river", "port"})["harbour"]["breakwater"]
    assert not _map(1, {"lake"})["harbour"]["breakwater"]


def test_a_citys_harbour_has_lights_and_cranes():
    def built(tags, population):
        harbour = _map(5, tags, harbour=plan(tags, 8, population))["harbour"]
        return harbour, [row["k"] for row in harbour["structures"] if row["k"] != "crane"]

    assert built({"coastal"}, 4000)[1] == []
    assert built({"coastal"}, 6000)[1] == ["lighthouse"]
    assert built({"coastal"}, 15000)[1] == ["lighthouse", "beacon"]
    assert built({"coastal"}, 60000)[1] == ["great-lighthouse", "beacon"]
    assert built({"river"}, 15000)[1] == ["beacon"]
    # At the harbour's mouth, or on the outermost pier.
    harbour, _kinds = built({"coastal"}, 15000)
    ends = [arm[-1] for arm in harbour["breakwater"]]
    assert [[row["x"], row["y"]] for row in harbour["structures"][:2]] == ends
    harbour, _kinds = built({"lake"}, 6000)
    assert [harbour["structures"][0]["x"], harbour["structures"][0]["y"]] == harbour["piers"][-1][1]
    assert "lighthouse" in describe(5, built({"coastal"}, 6000)[0])[1]


def test_the_number_of_cranes_varies_with_the_town():
    for population, wanted in ((4000, {0}), (6000, {0, 1}), (15000, {1, 2}), (60000, {2, 3, 4})):
        found = {sum(row["k"] == "crane" for row in _map(seed, {"coastal"}, harbour=plan(
            {"coastal"}, 8, population))["harbour"]["structures"]) for seed in range(20)}
        assert found == wanted, population


def test_the_harbours_district_gets_one_of_each_of_its_businesses():
    placed = [{"harbour-offices": 2, "bakers": 3}, {"bakers": 1}, {"warehouses": 1, "harbour-offices": 1}]
    ensure_row(placed, 1)
    assert placed == [{"harbour-offices": 1, "bakers": 3}, {"bakers": 1, "harbour-offices": 1, "warehouses": 1},
                      {"harbour-offices": 1}]
    rows = [(5, "warehouses", 2, 0), (4, "harbour-offices", 2, 1), (6, "harbour-offices", 2, 0), (1, "harbour-offices", 3, 0),
            (7, "bakers", 2, 0)]
    assert row_of(rows, 2) == [6, 5]


def test_the_planner_finds_the_harbour_where_the_map_draws_it():
    for tags, _kind in WET:
        for seed in range(4):
            assert _map(seed, tags, only=True) == _map(seed, tags)["harbour"], (tags, seed)


def test_the_rest_of_the_map_stays_and_a_walled_quay_has_a_gate():
    gates = 0
    for seed in range(0, 16, 2):
        with_it, without = _map(seed, {"coastal"}), _map(seed, {"coastal"}, harbour=None)
        assert without["harbour"] is None
        for part in ("cells", "vertices", "roads", "bridges", "river", "labels"):
            assert with_it[part] == without[part], part
        gate = with_it["harbour"]["gate"]
        if gate is not None:
            gates += 1
            assert gate in with_it["wall"]["loop"] and gate not in with_it["wall"]["towers"]
            assert with_it["harbour"]["road"][0] == gate
    assert gates


def test_a_dry_town_has_none_and_the_words_fit():
    assert _map(3, set())["harbour"] is None
    harbour = _map(3, {"lake"})["harbour"]
    name, text = describe(3, harbour)
    assert (name, text) == describe(3, harbour) and "lake" in text and "breakwater" not in text
    assert describe(3, harbour, {name})[0] != name


# --- the page -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Quayford", 2500, 8, tags=["coastal"])


@pytest.mark.django_db
def test_the_harbour_has_officials(town):
    held = set(town.offices.values_list("role__slug", flat=True))
    assert "quay-keeper" in held     # every harbour has at least one


@pytest.mark.django_db
def test_its_businesses_stand_by_the_entrance(town):
    data = ensure_map(town)
    homes, lots, harbour = ensure_homes(town, data), data["lots"], data["harbour"]
    assert town.layout["harbour_district"] == harbour["d"]
    here = {b.business_type.slug: b for b in harbour_businesses(town, data)}
    # Every kind the town has, unless all of it here lies on a street of the trade.
    for slug in ROW:
        mine = town.businesses.filter(business_type__slug=slug)
        if mine.exists():
            assert mine.filter(district__number=harbour["d"]).exists(), slug
            assert slug in here or not mine.filter(district__number=harbour["d"], street=None).exists(), slug
    assert here
    spots = {home["b"]: i for i, home in homes.items() if home["b"]}
    free = sorted(lot["h"] for lot in lots if "h" in lot and not lot.get("seat"))
    assert all(lots[spots[b.pk]]["h"] <= free[len(here) - 1] for b in here.values())


@pytest.mark.django_db
def test_a_dry_town_has_no_harbour_officials(make_town):
    dry = make_town("Dryford", 2500, 8)
    held = set(dry.offices.values_list("role__slug", flat=True))
    assert not held & {"quay-keeper", "harbour-pilot", "water-bailiff"}
    assert harbour_place(dry, ensure_map(dry)) is None


@pytest.mark.django_db
def test_a_click_shows_its_facts_and_it_can_be_bookmarked(town, client):
    client.force_login(town.owner)
    response = client.get(reverse("world:town_map", args=[town.pk]))
    page = response.content.decode()
    data = ensure_map(town)
    index = harbour_index(data)
    assert index == len(response.context["places"]) - 1
    place = response.context["places"][index]
    assert f'class="map-harbour" data-s="{index}"' in page and place["name"] in page and "swatch-quay" in page
    assert place["facts"][0][1] == data["harbour"]["n"] and place["text"]
    keeper = town.offices.filter(role__slug="quay-keeper").select_related("holder").first()
    if keeper.holder:
        assert keeper.holder.full_name in [row["name"] for row in place["officials"]]
    for row in place["trades"]:
        assert town.businesses.filter(business_type__name=row["name"]).count() == row["count"]
        assert client.get(row["url"]).status_code == 200
    mark = {"kind": "place", "key": str(index), "on": "1"}
    client.post(reverse("world:bookmark_set", args=[town.pk]), mark)
    assert town.bookmarks.get(kind=MarkKind.PLACE).label == place["name"]


@pytest.mark.django_db
def test_the_harbour_is_the_owners_alone(town, client, django_user_model):
    client.force_login(django_user_model.objects.create_user("stranger", password="a-long-test-password-1"))
    assert client.get(reverse("world:town_map", args=[town.pk])).status_code == 404
    answer = client.post(reverse("world:bookmark_set", args=[town.pk]), {"kind": "place", "key": "0", "on": "1"})
    assert answer.status_code == 404 and not town.bookmarks.exists()


@pytest.mark.django_db
def test_a_citys_map_shows_its_lighthouse(make_town, client):
    city = make_town("Lampford", 13000, 8, tags=["coastal"], generate=False)
    client.force_login(city.owner)
    response = client.get(reverse("world:town_map", args=[city.pk]))
    page = response.content.decode()
    assert response.status_code == 200 and "map-light-lamp" in page and "map-crane-arm" in page
    assert response.context["places"][-1]["landmarks"][:2] == ["Lighthouse", "Harbour light"]

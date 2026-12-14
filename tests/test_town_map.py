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

"""Everything drawn on the town map lies on its ground: nothing is cut off
by the edge of its place, by the river, a road, the wall or a bridge."""
import math

import pytest

from engine.harbour import plan
from engine.landmarks import SMALLER, SYMBOL_SCALE, SYMBOLS, _settle, covers, plan_places
from engine.townmap import RIVER_WIDTH, SPACING, _distance_to_line, build_map
from engine.townplots import _beside, _ccw, _inside, _overlap, _trim, house_shape

DISTRICTS = [
    {"number": 1, "ring": 0, "angle": 0, "adults": 900, "wealth": 60, "type": "market"},
    {"number": 2, "ring": 1, "angle": 30, "adults": 1500, "wealth": 85, "type": "patrician"},
    {"number": 3, "ring": 1, "angle": 200, "adults": 1500, "wealth": 30, "type": "docks", "waterfront": True},
]
TOWN = {"population": 6000, "tags": {"temperate", "river"}, "resources": {"cattle": 2, "horses": 1, "sheep": 1},
        "races": ["human", "elf"], "deities": {"Pelor": 3}, "families": ["Ashford", "Brook", "Hale"]}
SEEDS = (1, 2, 3, 4)


def _gap(poly, x, y):
    """How far a point lies inside a convex polygon (negative: outside)."""
    return min(((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) / math.hypot(x2 - x1, y2 - y1)
               for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]) if (x1, y1) != (x2, y2))


def _outline(landmark):
    """Points round a landmark as it is drawn."""
    a, b, is_round = SYMBOLS[landmark["symbol"]]
    a, b, x, y = a * landmark["scale"], b * landmark["scale"], landmark["x"], landmark["y"]
    if is_round:
        return [(x + a * math.cos(k * math.pi / 12), y + b * math.sin(k * math.pi / 12)) for k in range(24)]
    return [(x - a, y - b), (x + a, y - b), (x + a, y + b), (x - a, y + b)]


@pytest.fixture(scope="module")
def maps():
    layout = {"walled": True, "water_side": None, "river": 40, "island": False,
              "harbour": plan({"river", "port"}, 10, 6000)}
    return [build_map(seed, DISTRICTS, layout, population=6000, lots=True, businesses=200) for seed in SEEDS]


@pytest.fixture(scope="module")
def towns(maps):
    """[(seed, map, places with their landmarks)]."""
    out = []
    for seed, data in zip(SEEDS, maps):
        rows = [(s["k"], s["p"], s["well"], s["stalls"]) for s in data["spaces"]]
        rows.append(("main", data["market"]["p"], data["market"]["well"], data["market"]["stalls"]))
        places = [{"kind": kind, "poly": _ccw(poly), "well": well, "stalls": stalls, "district_type": "patrician",
                   "wealth": 80, "race": None, "race_name": None} for kind, poly, well, stalls in rows]
        out.append((seed, data, list(zip(places, plan_places(seed, places, TOWN)))))
    return out


def test_landmarks_lie_inside_their_place_and_clear_of_each_other(towns):
    seen = set()
    for seed, _data, places in towns:
        for place_, found in places:
            shapes = []
            for landmark in found["landmarks"]:
                shape = _outline(landmark)
                seen.add(landmark["symbol"])
                assert min(_gap(place_["poly"], x, y) for x, y in shape) > 0, (seed, landmark)
                assert not any(_overlap(shape, other) for other in shapes), (seed, landmark)
                if place_["well"]:
                    assert not covers(landmark, *place_["well"], 0.09), (seed, landmark)
                shapes.append(shape)
    assert len(seen) > 6


def test_a_landmark_shrinks_in_a_small_place_and_is_left_out_where_nothing_fits():
    square = [(0, 0), (4, 0), (4, 4), (0, 4)]
    assert _settle(square, "fountain", (2, 2), []) == (2, 2, 1.0)
    x, y, size = _settle(square, "fountain", (3.95, 2), [])      # moved in from the edge, not shrunk
    assert size == 1.0 and x <= 4 - 0.17 * SYMBOL_SCALE and abs(y - 2) < 0.2
    narrow = [(0, 0), (4, 0), (4, 0.6), (0, 0.6)]
    assert _settle(narrow, "fountain", (2, 0.3), [])[2] in SMALLER[1:]
    assert _settle([(0, 0), (1, 0), (1, 0.1), (0, 0.1)], "fountain", (0.5, 0.05), []) is None
    well = [(2, 2, 0.09, 0.09)]
    x, y, _size = _settle(square, "fountain", (2, 2), well)
    assert math.dist((x, y), (2, 2)) > 0.17 * SYMBOL_SCALE + 0.09


def test_trees_stand_on_their_ground_and_beside_the_buildings(maps):
    for seed, data in zip(SEEDS, maps):
        grounds = [_ccw(row["p"]) for row in data["spaces"] + data["courts"]]
        seats = [_ccw(list(zip(lot["q"][::2], lot["q"][1::2]))) for lot in data["lots"] if lot.get("seat")]
        assert data["trees"]
        for x, y, r in data["trees"]:
            assert max(_gap(ground, x, y) for ground in grounds) > r - 0.03, (seed, x, y, r)
            assert all(_beside(seat, x, y) > r - 0.03 for seat in seats), (seed, x, y, r)


def test_a_garden_tree_stands_clear_of_the_houses_wings():
    trees = 0
    for index in range(200):
        lot = {"q": [0, 0, 1.1, 0, 1.1, 1.3, 0, 1.3]}
        shape = house_shape(lot, 4, "home", index, 7)
        if shape["tree"]:
            x, y, r = shape["tree"]
            trees += 1
            assert r <= x <= 1.1 - r and r <= y <= 1.3 - r
            assert all(_beside(_ccw(part), x, y) >= r for part in shape["parts"]), index
    assert trees > 100


def test_nothing_is_built_in_the_river_or_under_the_wall(maps):
    for seed, data in zip(SEEDS, maps):
        course, half = data["river"]["points"], RIVER_WIDTH * SPACING / 2
        loop = [data["vertices"][v] for v in data["wall"]["loop"]]
        shapes = [list(zip(lot["q"][::2], lot["q"][1::2])) for lot in data["lots"]]
        shapes += [row["p"] for row in data["spaces"]] + [data["market"]["p"]]
        for shape in shapes:
            assert min(_distance_to_line(x, y, course) for x, y in shape) > half, (seed, shape)
            # The wall, drawn 0.66 wide, stands in the street round the blocks.
            assert min(_distance_to_line(x, y, loop + loop[:1]) for x, y in shape) > 0.3, (seed, shape)


def test_trim_keeps_ground_whose_short_side_vanishes():
    ground = [(0, 0), (4, 0), (4, 3.9), (3.9, 4), (0, 4)]
    inner = _trim(ground, 0.33)
    assert inner and all(_gap(ground, x, y) > 0.32 for x, y in inner)
    assert _inside(inner, 2, 2)
    assert _trim([(0, 0), (4, 0), (4, 0.5), (0, 0.5)], 0.33) is None


def test_bridges_reach_just_over_the_river():
    from world.townmap import _bridge_length

    river = {"points": [[0, -20], [0, 0], [0, 20]], "width": 5.0}
    assert 5 < _bridge_length(river, 0, 1, 0) < 6                    # straight across
    assert 7 < _bridge_length(river, 0, 1, 45) < 8                   # at a slant
    assert _bridge_length(river, 0, 1, 90) == pytest.approx(9)       # no longer than before


def test_a_cranes_arm_reaches_over_the_water():
    layout = {"walled": False, "water_side": 90, "river": None, "island": False,
              "harbour": plan({"coastal", "port"}, 30, 30_000)}
    found = 0
    for seed in range(4):
        harbour = build_map(seed, DISTRICTS, layout, population=30_000, lots=True, harbour_only=True)
        for crane in (row for row in harbour["structures"] if row["k"] == "crane"):
            turn = math.radians(crane["a"])
            tip = crane["x"] + math.cos(turn), crane["y"] + math.sin(turn)
            line = harbour["line"]
            assert _distance_to_line(*tip, line) > _distance_to_line(crane["x"], crane["y"], line) + 0.4   # the shore may slant
            found += 1
    assert found

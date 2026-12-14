"""The town map: geometry for a settlement's districts (map step 5).

Adapted from Oleg Dolya's (watabou) Medieval Fantasy City Generator
(github.com/watabou/TownGeneratorOS, GPL-3.0; this project is GPL-3.0 too):
Voronoi cells round the centre, relaxed; walls along the outline of the inner
cells, smoothed, with gates and towers; main roads from the gates to the
market by A* along the cell edges; a cell split at a gate where no edge
leads on (his Model.hx, CurtainWall.hx, Topology.hx). Changed for this
project: the districts come first (engine/districts.py) and take the cells
by their ring and direction, so a town of 2,000,000 maps as well as a small
town; equal-area points (a sunflower spiral) instead of his widening spiral;
water and river from the settlement's layout. docs/generator-design.md,
"Town map".

No Django. Randomness only from make_rng; scipy does the geometry only.
Coordinates are mathematical (x east, y north, angles anticlockwise from
east, as in engine/districts.py); the page flips y to draw.
"""
import heapq
import math

import numpy as np
from scipy.spatial import Voronoi

from engine.rng import make_rng

MAP_VERSION = 1
SPACING = 10.0              # map units between neighbouring town cells
CELL_ADULTS = 300           # adults per town cell ...
CELLS_PER_DISTRICT = (3, 12)  # ... within these bounds per district
VILLAGE_CELLS = (4, 10)     # a settlement without districts: one area of so many cells
JITTER = 0.25               # gauss noise on the points, x SPACING
RELAX = 2                   # Lloyd relaxation passes on the town cells
COUNTRY_SPACING = 1.7       # farmland cells are larger (x SPACING)
COUNTRY_DEPTH = (4.0, 0.3)  # the country reaches SPACING x a + town radius x b beyond the town
WATER_ARC = 80              # a coast covers the country within this many degrees of its side
ISLAND_SHORE = 1.5          # an island's land reaches this many SPACING beyond the town
GATE_EVERY = 7.0            # one gate per so many SPACING of wall, ...
GATES = (2, 16)             # ... within these bounds
ROAD_REUSE = 0.6            # an edge already a road costs this much: roads merge into arteries
RIVER_WIDTH = 0.5           # x SPACING
RIVER_OFFSET = 1.0          # off the centre (x SPACING), so the market is not in the water
GOLDEN = math.pi * (3 - math.sqrt(5))
# Blocks (his createAlleys): each town cell is cut in two again and again,
# at its longest side, until the pieces are small enough.
BLOCK_LIMIT = 1500          # above so many town cells: cells only (his block view of large cities)
BLOCK_AREA = (6.0, 12.0)    # the smallest block (map units^2), poor to rich districts
BLOCK_CHAOS = 0.15          # gauss noise on the cutting angle (radians)
SIZE_CHAOS = 0.8            # a block stops being cut below BLOCK_AREA x (1 + up to this)
EMPTY_LOT = 0.04            # a block left empty (a yard, a garden)
RIVER_BANK = 0.8            # blocks this close to the river (beyond its half width) are left out


def cell_counts(districts, population):
    """How many town cells each district gets: {number: cells}; without
    districts {None: cells} for the whole settlement."""
    if not districts:
        low, high = VILLAGE_CELLS
        return {None: max(low, min(high, round(population / CELL_ADULTS)))}
    low, high = CELLS_PER_DISTRICT
    return {d["number"]: max(low, min(high, round(d["adults"] / CELL_ADULTS))) for d in districts}


def _points(rng, n_town):
    """Town points (equal area, jittered), farmland points beyond them and a
    far frame that closes every real cell. Returns (array, n_town, n_land,
    town radius, map radius)."""
    points = []
    for i in range(n_town):
        r = SPACING * math.sqrt((i + 0.5) / math.pi)
        a = i * GOLDEN
        points.append((r * math.cos(a) + rng.gauss(0, JITTER * SPACING),
                       r * math.sin(a) + rng.gauss(0, JITTER * SPACING)))
    town_r = SPACING * math.sqrt(n_town / math.pi)
    edge = town_r + SPACING * COUNTRY_DEPTH[0] + town_r * COUNTRY_DEPTH[1]
    big = SPACING * COUNTRY_SPACING
    j = 0
    while True:
        r = math.sqrt(town_r ** 2 + (j + 0.5) * big ** 2 / math.pi)
        if r > edge + big:
            break
        a = (n_town + j) * GOLDEN
        points.append((r * math.cos(a) + rng.gauss(0, JITTER * big), r * math.sin(a) + rng.gauss(0, JITTER * big)))
        j += 1
    n_land = len(points)
    frame = edge * 2 + 4 * big
    points += [(frame * math.cos(k * math.pi / 12), frame * math.sin(k * math.pi / 12)) for k in range(24)]
    return np.array(points), n_land, town_r, edge


def _centroid(poly):
    """Area centroid of a polygon [(x, y)]."""
    area = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        cross = x1 * y2 - x2 * y1
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area) < 1e-9:
        return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    return cx / (3 * area), cy / (3 * area)


def _area(poly):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]))) / 2


def _voronoi(points, n_land, n_town):
    """Voronoi with RELAX Lloyd passes on the town points. Returns
    (vertices [[x, y]], cells [[vertex ids]] for the first n_land points)."""
    for _ in range(RELAX):
        vor = Voronoi(points)
        for i in range(n_town):
            region = vor.regions[vor.point_region[i]]
            if region and -1 not in region:
                points[i] = _centroid([tuple(vor.vertices[v]) for v in region])
    vor = Voronoi(points)
    used, cells = {}, []
    for i in range(n_land):
        region = vor.regions[vor.point_region[i]]
        if not region or -1 in region:
            raise ValueError("unbounded map cell")  # the frame prevents this
        px, py = points[i]
        ordered = sorted(region, key=lambda v: math.atan2(vor.vertices[v][1] - py, vor.vertices[v][0] - px))
        cells.append([used.setdefault(v, len(used)) for v in ordered])
    vertices = [None] * len(used)
    for old, new in used.items():
        vertices[new] = [float(vor.vertices[old][0]), float(vor.vertices[old][1])]
    return vertices, cells


def _town_first(cells, vertices, n_town):
    """The cells reordered so that the first n_town are the town: grown
    from the middle outwards through neighbouring cells, nearest the centre
    first, so the town is always one piece."""
    centres = [_centroid([vertices[v] for v in poly]) for poly in cells]
    neighbours = {i: set() for i in range(len(cells))}
    for owners in _edges(cells).values():
        for a in owners:
            neighbours[a].update(o for o in owners if o != a)
    start = min(range(len(cells)), key=lambda i: (math.hypot(*centres[i]), i))
    town, seen = [], {start}
    heap = [(math.hypot(*centres[start]), start)]
    while heap and len(town) < n_town:
        _r, i = heapq.heappop(heap)
        town.append(i)
        for j in neighbours[i]:
            if j not in seen:
                seen.add(j)
                heapq.heappush(heap, (math.hypot(*centres[j]), j))
    chosen = set(town)
    return [cells[i] for i in town] + [cells[i] for i in range(len(cells)) if i not in chosen]


def _gap(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _angle(x, y):
    return math.degrees(math.atan2(y, x)) % 360


def _assign(cells, vertices, n_town, districts, counts):
    """The district of each town cell. Each district starts at the cell
    nearest its place (the middle of its ring's band, in its direction) and
    grows from there into neighbouring free cells, the least filled
    district first, so every district is one area of the size it needs."""
    centres = [_centroid([vertices[v] for v in cells[i]]) for i in range(n_town)]
    if not districts:
        return {i: None for i in range(n_town)}, centres
    neighbours = {i: set() for i in range(n_town)}
    for owners in _edges(cells[:n_town]).values():
        for a in owners:
            neighbours[a].update(o for o in owners if o != a)
    seeds = {}
    before = 0
    for ring in sorted({d["ring"] for d in districts}):
        members = sorted((d for d in districts if d["ring"] == ring), key=lambda d: (d["angle"], d["number"]))
        total = sum(counts[d["number"]] for d in members)
        inner = SPACING * math.sqrt(before / math.pi)
        outer = SPACING * math.sqrt((before + total) / math.pi)
        r = 0.0 if before == 0 and len(members) == 1 else (inner + outer) / 2
        for d in members:
            a = math.radians(d["angle"])
            seeds[d["number"]] = (r * math.cos(a), r * math.sin(a))
        before += total

    def distance(i, number):
        return math.hypot(centres[i][0] - seeds[number][0], centres[i][1] - seeds[number][1])

    owner, filled, frontier = {}, {}, {}
    order = sorted(seeds, key=lambda n: (math.hypot(*seeds[n]), n))
    for number in order:
        start = min((i for i in range(n_town) if i not in owner), key=lambda i: (distance(i, number), i))
        owner[start] = number
        filled[number] = 1
        frontier[number] = [(distance(i, number), i) for i in neighbours[start]]
        heapq.heapify(frontier[number])
    closed = set()
    while len(owner) < n_town:
        growing = [n for n in order if n not in closed]
        if not growing:
            # A town cell cut off from the rest: the district of the nearest cell.
            for i in range(n_town):
                if i not in owner:
                    near = min(owner, key=lambda j: (math.hypot(centres[i][0] - centres[j][0],
                                                                centres[i][1] - centres[j][1]), j))
                    owner[i] = owner[near]
            break
        open_ = [n for n in growing if filled[n] < counts[n]] or growing
        number = min(open_, key=lambda n: (filled[n] / counts[n], n))
        heap = frontier[number]
        while heap and heap[0][1] in owner:
            heapq.heappop(heap)
        if not heap:
            # Boxed in: it stays as it is, its neighbours take the rest.
            closed.add(number)
            continue
        _d, cell = heapq.heappop(heap)
        owner[cell] = number
        filled[number] += 1
        for i in neighbours[cell]:
            if i not in owner:
                heapq.heappush(heap, (distance(i, number), i))
    return owner, centres


def _edges(cells):
    """{(a, b) with a < b: [cell indexes]}."""
    edges = {}
    for c, poly in enumerate(cells):
        for a, b in zip(poly, poly[1:] + poly[:1]):
            edges.setdefault((min(a, b), max(a, b)), []).append(c)
    return edges


def _outline(cells, inside):
    """The longest closed loop of vertex ids round the cells in `inside`."""
    edges = _edges(cells)
    links = {}
    for (a, b), owners in edges.items():
        if sum(1 for c in owners if c in inside) == 1:
            links.setdefault(a, []).append(b)
            links.setdefault(b, []).append(a)
    seen, loops = set(), []
    for start in sorted(links):
        if start in seen:
            continue
        loop, previous, current = [start], None, start
        seen.add(start)
        while True:
            options = [v for v in links[current] if v != previous and (v == start or v not in seen)]
            if not options:
                break
            nxt = options[0]
            if nxt == start:
                break
            loop.append(nxt)
            seen.add(nxt)
            previous, current = current, nxt
        loops.append(loop)
    return max(loops, key=len) if loops else []


def _smooth(vertices, loop, passes=2):
    """Round off a closed loop by moving its vertices (shared by the cells,
    so they stay joined) towards their neighbours (his smoothVertex)."""
    n = len(loop)
    for _ in range(passes):
        new = []
        for k in range(n):
            (ax, ay), (bx, by), (cx, cy) = (vertices[loop[k - 1]], vertices[loop[k]],
                                            vertices[loop[(k + 1) % n]])
            new.append([(ax + 2 * bx + cx) / 4, (ay + 2 * by + cy) / 4])
        for k, v in enumerate(loop):
            vertices[v] = new[k]


def _split(cells, kinds, owners, c, g, vertices):
    """Cut cell c in two from vertex g to its farthest vertex not next to
    it, so a road can go on from g (his gate split). Returns False when the
    cell is too small."""
    poly = cells[c]
    n = len(poly)
    if n < 4:
        return False
    i = poly.index(g)
    choices = [j for j in range(n) if (j - i) % n not in (0, 1, n - 1)]
    gx, gy = vertices[g]
    j = max(choices, key=lambda j: (math.hypot(vertices[poly[j]][0] - gx, vertices[poly[j]][1] - gy), -j))
    first = [poly[(i + k) % n] for k in range((j - i) % n + 1)]
    second = [poly[(j + k) % n] for k in range((i - j) % n + 1)]
    cells[c] = first
    cells.append(second)
    kinds.append(kinds[c])
    owners.append(owners[c])
    return True


def _astar(graph, vertices, start, goals, used):
    """Cheapest path from start to any goal vertex along the edges in
    `graph` ({v: [neighbours]}); edges in `used` cost ROAD_REUSE of their
    length. Returns the vertex list or None."""
    if start in goals:
        return [start]
    gx = sum(vertices[g][0] for g in goals) / len(goals)
    gy = sum(vertices[g][1] for g in goals) / len(goals)
    reach = max(math.hypot(vertices[g][0] - gx, vertices[g][1] - gy) for g in goals)

    def h(v):
        return max(0.0, math.hypot(vertices[v][0] - gx, vertices[v][1] - gy) - reach) * ROAD_REUSE

    best = {start: 0.0}
    came = {}
    heap = [(h(start), 0.0, start)]
    while heap:
        _f, cost, v = heapq.heappop(heap)
        if v in goals:
            path = [v]
            while path[-1] != start:
                path.append(came[path[-1]])
            return path[::-1]
        if cost > best.get(v, math.inf):
            continue
        for w in graph.get(v, ()):
            step = math.hypot(vertices[w][0] - vertices[v][0], vertices[w][1] - vertices[v][1])
            if (min(v, w), max(v, w)) in used:
                step *= ROAD_REUSE
            new = cost + step
            if new < best.get(w, math.inf):
                best[w] = new
                came[w] = v
                heapq.heappush(heap, (new + h(w), new, w))
    return None


def _around(cells):
    """{vertex: [cells it belongs to]}."""
    around = {}
    for c, poly in enumerate(cells):
        for v in poly:
            around.setdefault(v, []).append(c)
    return around


def _graph(edges, allowed):
    graph = {}
    for (a, b), owners in edges.items():
        if allowed((a, b), owners):
            graph.setdefault(a, []).append(b)
            graph.setdefault(b, []).append(a)
    return graph


def _river(layout, edge, rng):
    """The river's course: across the whole map along its direction, a
    little off the centre, gently winding. [(x, y)]."""
    if layout.get("river") is None:
        return None
    a = math.radians(layout["river"])
    dx, dy = math.cos(a), math.sin(a)
    px, py = -dy, dx
    offset = RIVER_OFFSET * SPACING * (1 if rng.random() < 0.5 else -1)
    phase, waves = rng.uniform(0, 2 * math.pi), rng.uniform(1.5, 2.5)
    amplitude = SPACING * rng.uniform(0.6, 1.2)
    course = []
    steps = 80
    for k in range(steps + 1):
        t = -1.3 * edge + 2.6 * edge * k / steps
        # Winding grows away from the centre, so the river stays near the market.
        wind = amplitude * math.sin(phase + waves * math.pi * t / edge) * min(1.0, abs(t) / (SPACING * 3))
        course.append((dx * t + px * (offset + wind), dy * t + py * (offset + wind)))
    return course


def _crossings(path, vertices, course):
    """Where a road crosses the river: [(x, y, road angle in degrees)]."""
    found = []
    for a, b in zip(path, path[1:]):
        (x1, y1), (x2, y2) = vertices[a], vertices[b]
        for (x3, y3), (x4, y4) in zip(course, course[1:]):
            d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
            if abs(d) < 1e-12:
                continue
            t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
            u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / d
            if 0 <= t <= 1 and 0 <= u <= 1:
                found.append((x1 + t * (x2 - x1), y1 + t * (y2 - y1), _angle(x2 - x1, y2 - y1)))
    return found


def _halves(poly, px, py, dx, dy):
    """Cut a convex polygon by the line through (px, py) along (dx, dy):
    (left part, right part, [the two cut points])."""
    left, right, cut = [], [], []
    n = len(poly)
    sides = [(x - px) * dy - (y - py) * dx for x, y in poly]
    for k in range(n):
        (x1, y1), s1 = poly[k], sides[k]
        (x2, y2), s2 = poly[(k + 1) % n], sides[(k + 1) % n]
        (left if s1 <= 0 else right).append((x1, y1))
        if (s1 < 0 < s2) or (s2 < 0 < s1):
            t = s1 / (s1 - s2)
            point = (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
            left.append(point)
            right.append(point)
            cut.append(point)
    return left, right, cut


def _blocks(rng, poly, smallest):
    """The blocks of one cell and its first (main) cut: ([polygons], [(x,
    y), (x, y)] or None)."""
    blocks, first = [], []

    def cut(piece, depth):
        area = _area(piece)
        if depth > 10 or area < smallest * (1 + SIZE_CHAOS * rng.random()):
            if rng.random() >= EMPTY_LOT or depth == 0:
                blocks.append(piece)
            return
        n = len(piece)
        k = max(range(n), key=lambda i: (math.hypot(piece[(i + 1) % n][0] - piece[i][0],
                                                    piece[(i + 1) % n][1] - piece[i][1]), -i))
        (ax, ay), (bx, by) = piece[k], piece[(k + 1) % n]
        # A noisy cut first; if it leaves a sliver, a straight one through the middle.
        for t, chaos in ((0.5 + rng.uniform(-0.15, 0.15), rng.gauss(0, BLOCK_CHAOS)), (0.5, 0.0)):
            px, py = ax + t * (bx - ax), ay + t * (by - ay)
            angle = math.atan2(by - ay, bx - ax) + math.pi / 2 + chaos
            left, right, points = _halves(piece, px, py, math.cos(angle), math.sin(angle))
            if len(points) == 2 and min(_area(left), _area(right)) >= 0.2 * area:
                break
        else:
            blocks.append(piece)
            return
        if depth == 0:
            first.extend(points)
        cut(left, depth + 1)
        cut(right, depth + 1)

    cut(poly, 0)
    return blocks, (first or None)


def _distance_to_line(x, y, course):
    best = math.inf
    for (x1, y1), (x2, y2) in zip(course, course[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        t = 0 if not length else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


def build_map(seed, districts, layout, streets=(), population=0):
    """The geometry of the town map.

    districts: [{"number", "ring", "angle", "adults", "wealth"}] (empty for a
    settlement without districts); layout: {"walled", "water_side", "river",
    "island"} (engine/districts.py plan_layout); streets: [(district number,
    business type slug)]. Returns a JSON-ready dict:
      vertices [[x, y]]; cells [{"v": [vertex ids], "d": district number or
      None, "k": "town" | "plaza" | "farm" | "water"}]; wall {"loop",
      "gates", "towers"} or None; roads, country_roads [[vertex ids]];
      river {"points", "width"} or None; bridges [[x, y, angle]];
      blocks per town cell ("b": [polygons]) up to BLOCK_LIMIT cells;
      streets [{"d", "trade", "points"}]; labels {number: [x, y, size]};
      radius (of the map), town_radius, version.
    """
    rng = make_rng(seed, "town map")
    counts = cell_counts(districts, population)
    n_town = sum(counts.values())
    points, n_land, town_r, edge = _points(rng, n_town)
    vertices, cells = _voronoi(points, n_land, n_town)
    cells = _town_first(cells, vertices, n_town)
    owner_of, centres = _assign(cells, vertices, n_town, districts, counts)
    owners = [owner_of.get(i) for i in range(len(cells))]
    kinds = ["town" if i < n_town else "farm" for i in range(len(cells))]
    plaza = min(range(n_town), key=lambda i: (math.hypot(*centres[i]), i))
    kinds[plaza] = "plaza"

    # Water: a coast or lake side, or the sea round an island.
    water_side = layout.get("water_side")
    for i in range(n_town, len(cells)):
        x, y = _centroid([vertices[v] for v in cells[i]])
        r = math.hypot(x, y)
        if layout.get("island") and r > town_r + ISLAND_SHORE * SPACING:
            kinds[i] = "water"
        elif water_side is not None and _gap(_angle(x, y), water_side) < WATER_ARC:
            kinds[i] = "water"

    # Walls round the inner rings (all of the town without an outside ring);
    # without walls the same outline only gives the roads their entries.
    by_number = {d["number"]: d for d in districts}
    walled = bool(layout.get("walled"))
    inside = {i for i in range(len(cells)) if kinds[i] in ("town", "plaza")
              and not (walled and owners[i] is not None and by_number[owners[i]]["ring"] == 3)}
    loop = _outline(cells, inside)
    if walled:
        _smooth(vertices, loop)

    # Gates: spread round the loop, never onto the water; where no edge leads
    # on from a gate, its cell is split (his gate split).
    perimeter = sum(math.hypot(vertices[a][0] - vertices[b][0], vertices[a][1] - vertices[b][1])
                    for a, b in zip(loop, loop[1:] + loop[:1]))
    wanted = max(GATES[0], min(GATES[1], round(perimeter / (GATE_EVERY * SPACING))))
    around = _around(cells)
    candidates = [v for v in loop if not any(kinds[c] in ("water", "plaza") for c in around[v])
                  and any(c not in inside for c in around[v])]
    gates = []
    if candidates:
        first = candidates[rng.randrange(len(candidates))]
        gates.append(first)
        while len(gates) < min(wanted, len(candidates)):
            def far(v):
                return min(math.hypot(vertices[v][0] - vertices[g][0], vertices[v][1] - vertices[g][1])
                           for g in gates)
            best = max(candidates, key=lambda v: (far(v), -v))
            if far(best) < 2 * SPACING:
                break
            gates.append(best)
    for g in gates:
        for side_inside in (True, False):
            side = [c for c in around[g] if (c in inside) == side_inside]
            if len(side) == 1 and _split(cells, kinds, owners, side[0], g, vertices):
                if side_inside:
                    inside.add(len(cells) - 1)
                around = _around(cells)

    course = _river(layout, edge, make_rng(seed, "town map", "river"))
    edges = _edges(cells)
    wall_edges = {(min(a, b), max(a, b)) for a, b in zip(loop, loop[1:] + loop[:1])}
    plaza_vertices = set(cells[plaza])
    used = set()

    inner = _graph(edges, lambda e, o: e not in wall_edges and all(c in inside for c in o))
    roads = []
    for g in gates:
        path = _astar(inner, vertices, g, plaza_vertices, used)
        if path and len(path) > 1:
            roads.append(path)
            used.update((min(a, b), max(a, b)) for a, b in zip(path, path[1:]))

    # Country roads: outside the loop, not across open water.
    outer = _graph(edges, lambda e, o: e not in wall_edges and not any(c in inside for c in o)
                   and not all(kinds[c] == "water" for c in o))
    country_roads = []
    reachable = [v for v in outer if not all(kinds[c] == "water" for c in around.get(v, ()))]
    for g in gates:
        if g not in outer:
            continue
        a = math.atan2(vertices[g][1], vertices[g][0])
        tx, ty = edge * math.cos(a), edge * math.sin(a)
        target = min(reachable, key=lambda v: (math.hypot(vertices[v][0] - tx, vertices[v][1] - ty), v))
        path = _astar(outer, vertices, g, {target}, used)
        if path and len(path) > 1:
            country_roads.append(path)
            used.update((min(a, b), max(a, b)) for a, b in zip(path, path[1:]))

    bridges = []
    if course:
        for path in roads + country_roads:
            bridges += [[round(x, 2), round(y, 2), round(a, 1)] for x, y, a in _crossings(path, vertices, course)]

    # Blocks: town cells cut into blocks (small and middling towns); none
    # by the river. The plaza stays open.
    wealth = {d["number"]: d.get("wealth", 50) for d in districts}
    blocks, main_cuts = {}, {}
    if n_town <= BLOCK_LIMIT:
        for c, cell in enumerate(cells):
            if kinds[c] != "town":
                continue
            share = wealth.get(owners[c], 50) / 100
            smallest = BLOCK_AREA[0] + (BLOCK_AREA[1] - BLOCK_AREA[0]) * share
            pieces, main = _blocks(make_rng(seed, "town map", "blocks", c), [tuple(vertices[v]) for v in cell],
                                   smallest)
            if course:
                bank = RIVER_WIDTH * SPACING / 2 + RIVER_BANK
                pieces = [p for p in pieces if _distance_to_line(*_centroid(p), course) > bank]
            blocks[c] = pieces
            if main:
                main_cuts[c] = main

    # Trade streets: the main cut through a cell of the district; in a
    # large city (no blocks) an edge of the district.
    street_rows = []
    taken = set()
    district_cells, district_edges = {}, {}
    for c, number in enumerate(owners):
        if number is not None and kinds[c] == "town":
            district_cells.setdefault(number, []).append(c)
    for e, o in edges.items():
        if e in wall_edges or e in used:
            continue
        for c in set(o):
            if owners[c] is not None and kinds[c] == "town":
                district_edges.setdefault(owners[c], []).append(e)
    for number, slug in sorted(streets, key=lambda s: (s[0], s[1])):
        with_cut = [c for c in district_cells.get(number, []) if c in main_cuts]
        if with_cut:
            free = [c for c in with_cut if ("cell", c) not in taken] or with_cut
            c = free[rng.randrange(len(free))]
            taken.add(("cell", c))
            points = main_cuts[c]
        else:
            options = sorted(set(district_edges.get(number, [])))
            if not options:
                continue
            free = [e for e in options if e not in taken] or options
            e = free[rng.randrange(len(free))]
            taken.add(e)
            points = [vertices[e[0]], vertices[e[1]]]
        street_rows.append({"d": number, "trade": slug,
                            "points": [[round(x, 2), round(y, 2)] for x, y in points]})

    # Labels: on the cell nearest the middle of the district.
    labels = {}
    groups = {}
    for c, number in enumerate(owners):
        if number is not None and kinds[c] in ("town", "plaza"):
            groups.setdefault(number, []).append(c)
    for number, members in groups.items():
        polys = [[vertices[v] for v in cells[c]] for c in members]
        areas = [_area(p) for p in polys]
        mids = [_centroid(p) for p in polys]
        total = sum(areas) or 1
        mx = sum(a * m[0] for a, m in zip(areas, mids)) / total
        my = sum(a * m[1] for a, m in zip(areas, mids)) / total
        x, y = min(mids, key=lambda m: math.hypot(m[0] - mx, m[1] - my))
        size = max(0.3 * SPACING, min(1.0 * SPACING, 0.1 * math.sqrt(total)))
        labels[number] = [round(x, 2), round(y, 2), round(size, 2)]

    towers = [v for k, v in enumerate(loop) if v not in gates and k % 2 == 0] if walled else []
    return {
        "version": MAP_VERSION,
        "radius": round(edge, 2), "town_radius": round(town_r, 2), "spacing": SPACING,
        "vertices": [[round(x, 2), round(y, 2)] for x, y in vertices],
        "cells": [{"v": poly, "d": owners[c], "k": kinds[c],
                   **({"b": [[[round(x, 2), round(y, 2)] for x, y in block] for block in blocks[c]]}
                      if c in blocks else {})} for c, poly in enumerate(cells)],
        "wall": {"loop": loop, "gates": gates, "towers": towers} if walled else None,
        "entries": [] if walled else gates,
        "roads": roads, "country_roads": country_roads,
        "river": {"points": [[round(x, 2), round(y, 2)] for x, y in course],
                  "width": RIVER_WIDTH * SPACING} if course else None,
        "bridges": bridges,
        "streets": street_rows,
        "labels": labels,
    }

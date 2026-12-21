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

from engine import harbour as harbours
from engine.rng import make_rng

MAP_VERSION = 13
SPACING = 10.0              # map units between neighbouring town cells
CELL_ADULTS = 300           # adults per town cell ...
HOUSE_CELL_ADULTS = 180     # ... where houses are drawn (step 6): room for a house per household
CELLS_PER_DISTRICT = (3, 12)  # ... within these bounds per district
HOUSE_CELLS_PER_DISTRICT = (3, 24)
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
BLOCK_AREA = (3.5, 8.0)     # the smallest block (map units^2), poor to rich districts
STREET = 0.33               # half the width of the streets between cells (map units, 15 m): 10 m ...
ALLEY = 0.12                # ... and of the alleys between blocks: 3.5 m
WEALTH_ROOM = (0.65, 1.5)   # cells per adults x this, poorest to richest district: the rich live roomier
BLOCK_CHAOS = 0.15          # gauss noise on the cutting angle (radians)
SIZE_CHAOS = 0.8            # a block stops being cut below BLOCK_AREA x (1 + up to this)
EMPTY_LOT = 0.04            # a block left empty (a yard, a garden)
# The market square where houses are drawn: 3 + 5 x sqrt(population / 1000)
# map units^2 (about 40 m across for a village, 80 m for a city of 30,000),
# at most half the plaza cell; the rest of the cell is a ring of blocks
# at least MARKET_RING deep, houses fronting the square.
MARKET_AREA = (3.0, 5.0)
MARKET_SHARE = 0.5
MARKET_RING = 1.3
RIVER_BANK = 0.8            # blocks this close to the river (beyond its half width) get no houses
GARDEN_BANK = 0.25          # ... but become gardens when all of them is this far from the water
# Lots and buildings (map step 6): blocks cut again into lots, one building
# each, for settlements whose people can be generated.
LOT_HOUSEHOLD = 1.4         # adults per household (generated towns average 1.4), for the number of lots
LOT_SHARE = (0.55, 1.0)     # lots per household, poorest to richest district: the poor share
TENEMENT = 4                # at most so many households in one building
# Where a district's businesses go among its buildings (assign_homes): a
# draw, each building weighted by how its trade leans (_pull) and by how
# far it is from businesses already placed (_apart). Distances in map
# units (45 m), each counted from the district's nearest building.
BUSY_REACH = 2.5            # most trades: by a busy lane (a main road, the market, a block's main lane)
MAIN_REACH = 4.0            # travellers' trades (inns, stables): by a main road, a gate or the market
NEIGHBOURHOOD_FLOOR = 0.6   # everyday trades (taverns, bakers): this much of the weight anywhere
WATER_REACH = 3.0           # sea trades: by the water
EDGE_REACH = 4.0            # nuisance trades (tanners, dyers): at the town's edge
KEEP_APART = 3.0            # businesses of one trade keep about this far apart ...
LODGING_APART = 8.0         # ... inns, taverns and the like from each other much further ...
CROWD = (1.2, 0.7)          # ... and any business a little from its neighbours: (reach, strength)
STREET_LEAN = 3             # a trade street follows its trade's pull to this power: more surely than one shop


def cell_counts(districts, population, houses=False):
    """How many town cells each district gets: {number: cells}; without
    districts {None: cells} for the whole settlement. With houses (step 6)
    the cells hold fewer adults, so every household finds a house."""
    per_cell = HOUSE_CELL_ADULTS if houses else CELL_ADULTS
    if not districts:
        low, high = VILLAGE_CELLS
        return {None: max(low, min(high if not houses else high * 2, round(population / per_cell)))}
    low, high = HOUSE_CELLS_PER_DISTRICT if houses else CELLS_PER_DISTRICT
    room = WEALTH_ROOM
    return {d["number"]: max(low, min(high, round(
        d["adults"] / per_cell * (room[0] + (room[1] - room[0]) * d.get("wealth", 50) / 100))))
        for d in districts}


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


def _blocks(rng, poly, smallest, empty=EMPTY_LOT):
    """The blocks of one cell, its first (main) cut and the blocks left
    without houses: ([polygons], [(x, y), (x, y)] or None, [polygons])."""
    blocks, first, spare = [], [], []

    def cut(piece, depth):
        area = _area(piece)
        if depth > 10 or area < smallest * (1 + SIZE_CHAOS * rng.random()):
            if rng.random() >= empty or depth == 0:
                blocks.append(piece)
            else:
                spare.append(piece)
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
    return blocks, (first or None), spare


def _shrink(poly, by, keep=True):
    """A convex polygon moved inwards by `by` (counter-clockwise first);
    when too small, the polygon itself (keep) or None."""
    from engine.townplots import _ccw, _inset, _trim

    inner = _inset(_ccw(poly), by) or (_trim(_ccw(poly), by) if keep else None)
    return inner if inner else (list(poly) if keep else None)


def _market_ring(cell, population):
    """The plaza cell as a market square ringed by blocks: ([blocks], square
    polygon), or ([], None) when the cell is too small for a ring. The square
    is the cell scaled about its middle; each ring block lies between one
    side of the cell and the same side of the square, so it is convex."""
    ground = _shrink(cell, STREET - ALLEY, keep=False)
    if not ground:
        return [], None
    area = _area(ground)
    want = MARKET_AREA[0] + MARKET_AREA[1] * math.sqrt(max(population, 0) / 1000)
    if want > area * MARKET_SHARE:
        return [], None
    cx, cy = _centroid(ground)
    reach = min(abs((x2 - x1) * (cy - y1) - (y2 - y1) * (cx - x1)) / max(math.hypot(x2 - x1, y2 - y1), 1e-9)
                for (x1, y1), (x2, y2) in zip(ground, ground[1:] + ground[:1]))
    scale = math.sqrt(want / area)
    if (1 - scale) * reach < MARKET_RING:
        return [], None
    square = [(cx + (x - cx) * scale, cy + (y - cy) * scale) for x, y in ground]
    ring = []
    n = len(ground)
    for k in range(n):
        piece = [ground[k], ground[(k + 1) % n], square[(k + 1) % n], square[k]]
        piece = _shrink(piece, ALLEY, keep=False)
        if piece and _area(piece) > 0.6:
            ring.append(piece)
    return ring, square


def _off_water(poly, course, margin):
    """A convex polygon cut back to `margin` from the river's centre line,
    or None when too little of it is left."""
    for _ in range(8):
        wx, wy = min(poly, key=lambda p: _distance_to_line(*p, course))
        if _distance_to_line(wx, wy, course) > margin - 1e-6:
            return poly
        cx, cy = _centroid(poly)
        if _distance_to_line(cx, cy, course) <= margin:
            return None
        # Cut along the stretch of river nearest its wettest corner.
        best = None
        for (x1, y1), (x2, y2) in zip(course, course[1:]):
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy)
            if not length:
                continue
            t = max(0.0, min(1.0, ((wx - x1) * dx + (wy - y1) * dy) / length ** 2))
            gap = math.hypot(wx - x1 - t * dx, wy - y1 - t * dy)
            if best is None or gap < best[0]:
                best = (gap, x1, y1, dx / length, dy / length)
        _gap, x1, y1, ux, uy = best
        nx, ny = -uy, ux
        if (cx - x1) * nx + (cy - y1) * ny < 0:
            nx, ny = -nx, -ny
        left, right, points = _halves(poly, x1 + nx * margin, y1 + ny * margin, ux, uy)
        if len(points) != 2:
            return None
        side = (cx - x1 - nx * margin) * uy - (cy - y1 - ny * margin) * ux
        poly = left if side <= 0 else right
        if len(poly) < 3 or _area(poly) < 0.3:
            return None
    return None


def _distance_to_line(x, y, course):
    best = math.inf
    for (x1, y1), (x2, y2) in zip(course, course[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        t = 0 if not length else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


def lot_targets(districts, population, businesses=0):
    """How many lots (buildings) each district gets: its households, the
    poorer ones sharing, plus its businesses. {number or None: lots}."""
    if not districts:
        return {None: max(1, round(population / LOT_HOUSEHOLD + businesses))}
    low, high = LOT_SHARE
    return {d["number"]: max(1, round(d["adults"] / LOT_HOUSEHOLD * (low + (high - low) * d.get("wealth", 50) / 100)
                                      + d.get("businesses", 0)))
            for d in districts}


def _segment_distances(points, segments):
    """Distance from each point to the nearest segment (numpy)."""
    if not segments or not points:
        return [math.inf] * len(points)
    p = np.array(points, dtype=float)[:, None, :]
    s = np.array(segments, dtype=float)
    a, b = s[None, :, 0, :], s[None, :, 1, :]
    ab = b - a
    length = (ab ** 2).sum(-1)
    length[length == 0] = 1e-12
    t = np.clip(((p - a) * ab).sum(-1) / length, 0, 1)
    nearest = a + t[..., None] * ab
    return np.sqrt(((p - nearest) ** 2).sum(-1)).min(1).tolist()


def _relative(values):
    """Distances as a numpy array counted from the smallest, or None when
    there are none (no water, say)."""
    if values is None or any(v is None for v in values):
        return None
    a = np.array(values, dtype=float)
    if not len(a) or not np.isfinite(a).all():
        return None
    return a - a.min()


def _pull(info, lane, main, water, edge):
    """How strongly a business of one trade is drawn to each of some places,
    from their distances (numpy arrays from _relative; water and edge may
    be None): by its placement (engine/districts.py PLACEMENTS) most trades
    to a busy lane, travellers' trades to a main road, a gate or the market,
    everyday trades nearly anywhere; sea trades also to the water, nuisance
    trades to the town's edge.

    info: {"placement", "group", "nuisance"} of the trade."""
    placement = info.get("placement") or "quarter"
    if placement == "travellers":
        weight = np.exp(-main / MAIN_REACH)
    elif placement == "neighbourhood":
        weight = NEIGHBOURHOOD_FLOOR + (1 - NEIGHBOURHOOD_FLOOR) * np.exp(-lane / BUSY_REACH)
    else:
        weight = np.exp(-lane / BUSY_REACH)
    if info.get("group") == "maritime" and water is not None:
        weight = weight * np.exp(-water / WATER_REACH)
    if info.get("nuisance") and edge is not None:
        weight = weight * np.exp(-edge / EDGE_REACH)
    return weight


def _apart(distance, reach, strength=1.0):
    """1 far from the nearest business counted, down to 1 - strength on it."""
    if distance is None:
        return 1.0
    return 1 - strength * np.exp(-(distance / reach) ** 2)


def _pick(rng, weights):
    """An index drawn by the weights (uniform if they are all 0)."""
    total = float(weights.sum())
    if not total > 0:
        return rng.randrange(len(weights))
    k = int(np.searchsorted(np.cumsum(weights), rng.random() * total, side="right"))
    return min(k, len(weights) - 1)


def _harbour(plan, town_r, vertices, cells, kinds, owners, edges, docks, course, bridges, wall_edges, middle,
             detailed, rng):
    """engine/harbour.py place() with the map's cells and edges."""
    middles = {}

    def centre(c):
        if c not in middles:
            middles[c] = _centroid([vertices[v] for v in cells[c]])
        return middles[c]

    shore = []
    for (a, b), o in edges.items():
        wet = [c for c in o if kinds[c] == "water"]
        dry = [c for c in o if kinds[c] != "water"]
        if not (wet and dry):
            continue
        (x1, y1), (x2, y2) = vertices[a], vertices[b]
        size = math.hypot(x2 - x1, y2 - y1)
        if size < 1e-9:
            continue
        nx, ny = (y2 - y1) / size, (x1 - x2) / size
        (lx, ly), (wx, wy) = centre(dry[0]), centre(wet[0])
        if nx * (wx - lx) + ny * (wy - ly) < 0:
            nx, ny = -nx, -ny
        shore.append(((x1, y1), (x2, y2), (nx, ny), owners[dry[0]], kinds[dry[0]] in ("town", "plaza")))
    return harbours.place(
        plan, town_r, shore,
        [[tuple(vertices[v]) for v in poly] for c, poly in enumerate(cells) if kinds[c] == "water"],
        [([tuple(vertices[v]) for v in poly], owners[c]) for c, poly in enumerate(cells)
         if kinds[c] in ("town", "plaza")],
        docks, course, RIVER_WIDTH * SPACING, bridges, [(vertices[a], vertices[b]) for a, b in wall_edges],
        middle, detailed, rng)


def _harbour_way(harbour, vertices, inner, wall_edges, gates, goals, used, course):
    """Adds the harbour's "road" to the market along the streets (none that
    would need another bridge) and, where the town wall runs along the quay,
    its "gate"."""
    def dry(path):
        """Not through the river, nor over it."""
        points = [tuple(vertices[v]) for v in path]
        points += [((x1 + x2) / 2, (y1 + y2) / 2) for (x1, y1), (x2, y2) in zip(points, points[1:])]
        return not course or (not _crossings(path, vertices, course) and min(
            _segment_distances(points, list(zip(course, course[1:])))) > RIVER_WIDTH * SPACING / 2 + 0.3)

    harbour["gate"] = harbour["road"] = None
    line = list(zip(harbour["line"], harbour["line"][1:]))
    reach = 0.7 * SPACING if harbour["kind"] == harbours.RIVER else 0.5
    ids = sorted(inner)
    x, y = harbour["line"][len(harbour["line"]) // 2]
    near = [v for v, d in zip(ids, _segment_distances([tuple(vertices[v]) for v in ids], line)) if d <= reach]
    for v in sorted(near, key=lambda v: (math.hypot(vertices[v][0] - x, vertices[v][1] - y), v)):
        path = _astar(inner, vertices, v, goals, used)
        if path and len(path) > 1 and dry(path):
            harbour["road"] = path
            if v not in gates and any(v in edge for edge in wall_edges):
                harbour["gate"] = v
            return


def build_map(seed, districts, layout, streets=(), population=0, lots=False, businesses=0, trades=None,
              harbour_only=False):
    """The geometry of the town map.

    districts: [{"number", "ring", "angle", "adults", "wealth",
    "waterfront"}] (empty for a settlement without districts); layout:
    {"walled", "water_side", "river", "island"} (engine/districts.py
    plan_layout) and perhaps "harbour" (engine/harbour.py plan) and
    "peoples" (engine/townplots.py furnish); streets: [(district number,
    business type slug)]; trades: {type slug: {"placement", "group",
    "nuisance"}}, for where its street lies (_pull). Returns a JSON-ready dict:
      vertices [[x, y]]; cells [{"v": [vertex ids], "d": district number or
      None, "k": "town" | "plaza" | "farm" | "water"}]; wall {"loop",
      "gates", "towers"} or None; roads, country_roads [[vertex ids]];
      river {"points", "width"} or None; bridges [[x, y, angle]];
      blocks per town cell ("b": [polygons]) up to BLOCK_LIMIT cells;
      streets [{"d", "trade", "points"}]; labels {number: [x, y, size]};
      lots [{"d", "q", "a", "r" (to a main road or the market), "s" (to a
      busy lane), "e" (to the town's edge), "w" (to the water, if any),
      "seat"}];
      harbour (engine/harbour.py place, with "gate", a vertex of the town
      wall, and "road" [vertex ids] to the market, both or None, its
      "entrance" [x, y] and district "d") or None; lots of that district
      carry "h", how far they are from the entrance;
      radius (of the map), town_radius, version.
    harbour_only: stop at the harbour and return only it (world/districts.py
    asks where it will lie before it places the businesses; the same
    districts and layout always give the same harbour).
    """
    rng = make_rng(seed, "town map")
    counts = cell_counts(districts, population, houses=lots)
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
    docks = {d["number"] for d in districts if d.get("waterfront")}
    wharf = layout.get("harbour")
    if wharf and layout.get("island"):
        # Fields lie between an island's town and the sea: a bay lets the
        # harbour in, before the docks where there are any.
        bay = next((d["angle"] for d in districts if d["number"] in docks and d["ring"] > 0), None)
        if bay is None:
            bay = make_rng(seed, "town map", "harbour").uniform(0, 360)
        for i in range(n_town, len(cells)):
            if _gap(_angle(*_centroid([vertices[v] for v in cells[i]])), bay) < harbours.cove(town_r, wharf["size"]):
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
    # The owner's choice: half or twice the usual number of gates.
    if layout.get("gates") == "few":
        wanted = max(GATES[0], wanted // 2)
    elif layout.get("gates") == "many":
        wanted = min(GATES[1] * 2, wanted * 2)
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
    harbour = None
    if wharf:
        harbour = _harbour(wharf, town_r, vertices, cells, kinds, owners, edges, docks, course, bridges,
                           wall_edges if walled else (), centres[plaza], n_town <= BLOCK_LIMIT, make_rng(seed, "town map", "cranes"))
    if harbour:
        _harbour_way(harbour, vertices, inner, wall_edges if walled else (), gates, plaza_vertices, used, course)
        x, y = harbour["line"][len(harbour["line"]) // 2]
        if harbour["road"]:
            x, y = (round(v, 2) for v in vertices[harbour["road"][0]])
        harbour["entrance"] = [x, y]
        nearest = min((c for c in range(len(cells)) if kinds[c] in ("town", "plaza")), key=lambda c: (
            min(_segment_distances([(x, y)], [(vertices[a], vertices[b]) for a, b in zip(
                cells[c], cells[c][1:] + cells[c][:1])])), math.dist(_centroid([vertices[v] for v in cells[c]]), (x, y)), c))
        harbour["d"] = owners[nearest]
    if harbour_only:
        return harbour

    # Blocks: town cells cut into blocks (small and middling towns); none
    # by the river. The plaza stays open.
    wealth = {d["number"]: d.get("wealth", 50) for d in districts}
    blocks, main_cuts = {}, {}
    # Blocks without houses (left empty by the cut, or on the river bank
    # but clear of the water): gardens and orchards where houses are drawn.
    spare_blocks = []
    if n_town <= BLOCK_LIMIT:
        for c, cell in enumerate(cells):
            if kinds[c] != "town":
                continue
            share = wealth.get(owners[c], 50) / 100
            smallest = BLOCK_AREA[0] + (BLOCK_AREA[1] - BLOCK_AREA[0]) * share
            # Streets round the cell, alleys between its blocks.
            ground = _shrink([tuple(vertices[v]) for v in cell], STREET - ALLEY)
            pieces, main, empty = _blocks(make_rng(seed, "town map", "blocks", c), ground, smallest)
            pieces = [p for p in (_shrink(p, ALLEY, keep=False) for p in pieces) if p]
            empty = [p for p in (_shrink(p, ALLEY, keep=False) for p in empty) if p]
            if course:
                bank = RIVER_WIDTH * SPACING / 2 + RIVER_BANK
                water = RIVER_WIDTH * SPACING / 2 + GARDEN_BANK
                empty += [p for p in pieces if _distance_to_line(*_centroid(p), course) <= bank]
                pieces = [p for p in pieces if _distance_to_line(*_centroid(p), course) > bank]
                pieces, empty = ([p for p in (_off_water(p, course, water) for p in some) if p]
                                 for some in (pieces, empty))
            spare_blocks += [(owners[c], p) for p in empty]
            blocks[c] = pieces
            if main and not (course and min(_distance_to_line(x, y, course) for x, y in
                                            (main[0], main[1], ((main[0][0] + main[1][0]) / 2,
                                                                (main[0][1] + main[1][1]) / 2)))
                             <= RIVER_WIDTH * SPACING / 2 + RIVER_BANK):
                main_cuts[c] = main  # not one across the river
    # Where houses are drawn the plaza is a market square ringed by blocks.
    plaza_poly = _shrink([tuple(vertices[v]) for v in cells[plaza]], STREET) or [tuple(vertices[v])
                                                                                for v in cells[plaza]]
    if lots and n_town <= BLOCK_LIMIT:
        ring, square_poly = _market_ring([tuple(vertices[v]) for v in cells[plaza]], population)
        if course:
            bank = RIVER_WIDTH * SPACING / 2 + RIVER_BANK
            water = RIVER_WIDTH * SPACING / 2 + GARDEN_BANK
            ring = [p for p in ring if _distance_to_line(*_centroid(p), course) > bank]
            ring = [p for p in (_off_water(p, course, water) for p in ring) if p]
        if ring:
            blocks[plaza] = ring
            plaza_poly = square_poly

    if course and lots:
        plaza_poly = _off_water(plaza_poly, course, RIVER_WIDTH * SPACING / 2 + GARDEN_BANK) or plaza_poly

    # Plots, open spaces, courts and trees (engine/townplots.py).
    segments = [(vertices[a], vertices[b]) for path in roads + country_roads for a, b in zip(path, path[1:])]
    square = cells[plaza]
    segments += [(vertices[a], vertices[b]) for a, b in zip(square, square[1:] + square[:1])]
    # Busy lanes: those and the main lane through each block of town; the
    # shore (river banks too); the town's edge, where its cells meet the
    # fields or the water.
    lanes = segments + [(tuple(main[0]), tuple(main[1])) for main in main_cuts.values()]
    town_kinds = ("town", "plaza")
    shore = [(vertices[a], vertices[b]) for (a, b), o in edges.items()
             if any(kinds[c] == "water" for c in o) and any(kinds[c] != "water" for c in o)]
    if course:
        shore += list(zip(course, course[1:]))
    if harbour:  # the boat trades gather by the harbour, not anywhere on the water
        shore = list(zip(harbour["line"], harbour["line"][1:]))
    rim = [(vertices[a], vertices[b]) for (a, b), o in edges.items()
           if any(kinds[c] in town_kinds for c in o)
           and (len(o) == 1 or any(kinds[c] not in town_kinds for c in o))]

    def nearness(points):
        """The distances of some points to the main roads, busy lanes, water
        and edge, for _pull."""
        return {"main": _relative(_segment_distances(points, segments)),
                "lane": _relative(_segment_distances(points, lanes)),
                "water": _relative(_segment_distances(points, shore)) if shore else None,
                "edge": _relative(_segment_distances(points, rim)) if rim else None}

    def street_pull(info, points):
        """A trade street's pull to each of some places (every one on a busy lane)."""
        near = nearness(points)
        return _pull(info, np.zeros(len(points)), near["main"], near["water"], near["edge"]) ** STREET_LEAN
    furnished = {"lots": [], "spaces": [], "courts": [], "trees": []}
    if lots and blocks:
        from engine.townplots import furnish

        block_list = [(owners[c], piece) for c in sorted(blocks) for piece in blocks[c]]
        ring = {k for k, c in enumerate(c for c in sorted(blocks) for _piece in blocks[c]) if c == plaza}
        block_road = _segment_distances([_centroid(p) for _n, p in block_list], segments)
        info = {d["number"]: {"type": d.get("type"), "wealth": d.get("wealth", 50)} for d in districts}
        seats = {d["number"]: d["seats"] for d in districts if d.get("seats")}
        furnished = furnish(seed, block_list, info, lot_targets(districts, population, businesses), block_road,
                            fixed=ring, seats=seats, spare=spare_blocks, peoples=layout.get("peoples"))
    lot_rows = furnished["lots"]
    from engine.townplots import _stalls

    px, py = _centroid(plaza_poly)
    market = {"p": [[round(x, 2), round(y, 2)] for x, y in plaza_poly], "well": [round(px, 2), round(py, 2)],
              "stalls": [[round(x, 2), round(y, 2), round(a, 1)]
                         for x, y, a in _stalls(make_rng(seed, "town map", "market"), plaza_poly)]}

    # Trade streets: the main cut through a cell of the district; in a
    # large city (no blocks) an edge of the district. Which one, by how the
    # trade leans (_pull, with every main cut a busy lane): a street of
    # boatmen by the water, of tanners at the edge.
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
        info = (trades or {}).get(slug) or {}
        if with_cut:
            free = [c for c in with_cut if ("cell", c) not in taken] or with_cut
            c = free[_pick(rng, street_pull(info, [_centroid([vertices[v] for v in cells[c]]) for c in free]))]
            taken.add(("cell", c))
            points = main_cuts[c]
        else:
            options = sorted(set(district_edges.get(number, [])))
            if not options:
                continue
            free = [e for e in options if e not in taken] or options
            e = free[_pick(rng, street_pull(info, [((vertices[a][0] + vertices[b][0]) / 2,
                                                    (vertices[a][1] + vertices[b][1]) / 2) for a, b in free]))]
            taken.add(e)
            points = [vertices[e[0]], vertices[e[1]]]
        street_rows.append({"d": number, "trade": slug,
                            "points": [[round(x, 2), round(y, 2)] for x, y in points]})

    # How far each lot lies from a main road or the market square, a busy
    # lane, the town's edge and the water: where businesses go (assign_homes).
    if lot_rows:
        middles = [(sum(row["q"][0::2]) / 4, sum(row["q"][1::2]) / 4) for row in lot_rows]
        columns = {"r": segments, "s": lanes, "e": rim, "w": shore}
        for key, lines in columns.items():
            if not lines:
                continue
            for row, d in zip(lot_rows, _segment_distances(middles, lines)):
                row[key] = round(d, 2)
        if harbour:
            for row, middle in zip(lot_rows, middles):
                if row["d"] == harbour["d"]:
                    row["h"] = round(math.dist(middle, harbour["entrance"]), 2)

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

    towers = [v for k, v in enumerate(loop) if v not in gates and k % 2 == 0
              and not (harbour and v == harbour["gate"])] if walled else []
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
        "harbour": harbour,
        "streets": street_rows,
        "labels": labels,
        "lots": lot_rows,
        "spaces": furnished["spaces"], "courts": furnished["courts"], "trees": furnished["trees"],
        "market": market,
    }


def _spread(rng, rest, free, lots, centres, placed):
    """Lots for the businesses in `rest`, one each from `free` while they
    last (None after): each drawn with a weight by how its trade leans
    (_pull) x how far the lot is from businesses already there (_apart:
    from any a little, from its own trade more, inns and taverns from each
    other most). placed: [(lot, business)] already in the district."""
    xy = np.array([centres[i] for i in free], dtype=float)

    def column(key, fallback=None):
        return _relative([lots[i].get(key, lots[i].get(fallback)) for i in free])

    zeros = np.zeros(len(free))
    main = column("r")
    main = zeros if main is None else main
    lane = column("s", "r")
    lane = zeros if lane is None else lane
    water, edge = column("w"), column("e")
    open_lots = np.ones(len(free), dtype=bool)
    near_any = np.full(len(free), np.inf)
    near_kind, near_lodging = {}, np.full(len(free), np.inf)

    def mark(x, y, b):
        d = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
        np.minimum(near_any, d, out=near_any)
        kind = b.get("type")
        near_kind[kind] = np.minimum(near_kind[kind], d) if kind in near_kind else d
        if b.get("group") == "lodging":
            np.minimum(near_lodging, d, out=near_lodging)

    for i, b in placed:
        mark(*centres[i], b)
    chosen = []
    for b in rest:
        if not open_lots.any():
            chosen.append(None)
            continue
        weight = (_pull(b, lane, main, water, edge) * _apart(near_any, *CROWD)
                  * _apart(near_kind.get(b.get("type")), KEEP_APART))
        if b.get("group") == "lodging":
            weight = weight * _apart(near_lodging, LODGING_APART)
        weight = np.where(open_lots, weight, 0.0)
        if not weight.sum() > 0:
            weight = open_lots.astype(float)
        k = _pick(rng, weight)
        open_lots[k] = False
        chosen.append(free[k])
        mark(xy[k, 0], xy[k, 1], b)
    return chosen


def assign_homes(seed, lots, businesses, households):
    """Who lives and works in which building (map step 6).

    lots: the map's lots [{"d", "q", "a", "r", "s", "e", "w", "seat"}];
    businesses: [{"id", "d", "type", "placement", "group", "nuisance",
    "street": [[x, y], [x, y]] or None}]; households: [{"id", "d",
    "wealth", "rank" (0-1 in the settlement), "business": id of a business
    in its district that one of its adults owns, or None}]. Returns {lot
    index: {"b": business id or None, "h": [household ids], "t": tier}}.

    Per district: the seats' buildings (lots with "seat") go to businesses
    of their type, and are nobody's home otherwise; in the harbour's
    district (lots with "h") one business of each kind of
    engine/harbour.py ROW takes the lots nearest its entrance; businesses on a trade
    street take the lots nearest that street; the others are drawn over
    the district (_spread): near where their trade leans, apart from their
    own kind (inns and taverns far apart), never in one heap; an owner's
    household lives in the business (the shop-house). The other households
    take the rest by wealth, the richest the largest lot; when there are
    more households than lots the poorest share the smallest (two to a
    building if that is enough, up to TENEMENT). Businesses that find no lot share one."""
    rng = make_rng(seed, "town map", "homes")
    by_district = {}
    for i, lot in enumerate(lots):
        by_district.setdefault(lot["d"], []).append(i)
    homes = {}

    def home(i):
        return homes.setdefault(i, {"b": None, "h": []})

    centres = {i: (sum(lot["q"][0::2]) / 4, sum(lot["q"][1::2]) / 4) for i, lot in enumerate(lots)}
    business_lot = {}
    for number in sorted(by_district, key=lambda n: (n is None, n or 0)):
        free = [i for i in by_district[number] if not lots[i].get("seat")]
        mine = sorted((b for b in businesses if b["d"] == number), key=lambda b: b["id"])
        for i in by_district[number]:
            seat = lots[i].get("seat")
            match = next((b for b in mine if b.get("type") == seat and b["id"] not in business_lot), None)
            if seat and match:
                home(i)["b"] = match["id"]
                business_lot[match["id"]] = i
        # The harbour's businesses by its entrance.
        by_quay = [i for i in free if "h" in lots[i]]
        if by_quay:
            row = harbours.row([(b["id"], b.get("type"), number, bool(b.get("street"))) for b in mine
                                if b["id"] not in business_lot], number)
            for key, i in zip(row, sorted(by_quay, key=lambda i: (lots[i]["h"], i))):
                home(i)["b"] = key
                business_lot[key] = i
                free.remove(i)
        streets = {}
        for b in mine:
            if b.get("street") and b["id"] not in business_lot:
                streets.setdefault(tuple(map(tuple, b["street"])), []).append(b)
        for line, members in sorted(streets.items()):
            near = _segment_distances([centres[i] for i in free], [line])
            ranked = [i for _d, i in sorted(zip(near, free))]
            for b, i in zip(members, ranked):
                home(i)["b"] = b["id"]
                business_lot[b["id"]] = i
                free.remove(i)
        rest = [b for b in mine if b["id"] not in business_lot]
        rng.shuffle(rest)
        placed = [(business_lot[b["id"]], b) for b in mine if b["id"] in business_lot]
        spots = _spread(rng, rest, free, lots, centres, placed) if free else [None] * len(rest)
        taken = {i for i in spots if i is not None}
        free = [i for i in free if i not in taken]
        for b, i in zip(rest, spots):
            if i is None:
                i = rng.choice(by_district[number])
            if homes.get(i, {}).get("b") is None:
                home(i)["b"] = b["id"]
            business_lot[b["id"]] = i
        # Households.
        living = sorted((h for h in households if h["d"] == number), key=lambda h: (-h["wealth"], h["id"]))
        others = []
        for h in living:
            if h.get("business") in business_lot:
                home(business_lot[h["business"]])["h"].append(h["id"])
            else:
                others.append(h)
        if not by_district[number]:
            continue
        free.sort(key=lambda i: (-lots[i]["a"], i))
        if not free:
            free = sorted((i for i in by_district[number] if not lots[i].get("seat")),
                          key=lambda i: (-lots[i]["a"], i)) or sorted(by_district[number])
        if len(others) <= len(free):
            for h, i in zip(others, free):
                home(i)["h"].append(h["id"])
            continue
        # Too few lots: the poorest share the smallest ones, two to a
        # building if that is enough, otherwise three, up to TENEMENT.
        extra = len(others) - len(free)
        for size in range(2, TENEMENT + 1):
            shared = min(len(free), math.ceil(extra / (size - 1)))
            if shared < len(free) or size == TENEMENT:
                break
        own = len(free) - shared
        for h, i in zip(others[:own], free[:own]):
            home(i)["h"].append(h["id"])
        tenements = free[own:]
        for k, h in enumerate(others[own:]):
            home(tenements[k % len(tenements)])["h"].append(h["id"])
    # Each building's tier (engine/townplots.py), from its richest
    # household; a shared building is a poor one.
    from engine.townplots import house_tier

    rank = {h["id"]: h.get("rank", 0.5) for h in households}
    for home in homes.values():
        tier = max((house_tier(rank[h]) for h in home["h"] if h in rank), default=2)
        if len(home["h"]) > 1 and not home["b"]:
            tier = min(tier, 1)
        home["t"] = tier
    return homes

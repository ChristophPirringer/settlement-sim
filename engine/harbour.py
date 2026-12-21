"""The harbour of a town on the water: how large it is, and its quay, piers
and breakwater on the town map. docs/generator-design.md, "Harbour".

1. plan(): kind and size from the settlement's tags, the number of piers
   from its sea trades. No random draws, so the rest of the map stays as it
   is.
2. place(): one bounded stretch of shore, by the docks if the town has a
   waterfront district, otherwise where the water comes nearest the market.
   At a coast or lake the quay lies before the shore between town and
   water; on a river along one bank, clear of the bridges.
3. describe(): its name and a plain description.

No Django. Coordinates as in engine/townmap.py (map units, y north).
"""
import math

import numpy as np

from engine.rng import make_rng

SEA, RIVER, LAKE = "sea", "river", "lake"
SIZE = {SEA: 3, RIVER: 2, LAKE: 1}        # a port is one larger
PIERS = {1: (1, 3), 2: (2, 4), 3: (3, 6), 4: (4, 9)}   # by size: with few and with many sea trades
MANY_TRADES = 30                          # so many sea trades (businesses) give the most piers
LENGTH = {1: 7.0, 2: 11.0, 3: 16.0, 4: 22.0}   # of the quay, map units (15 m), in a town of radius TOWN
PIER_LENGTH = {1: 2.2, 2: 3.2, 3: 4.5, 4: 5.5}
TOWN = 30.0                               # larger towns: x sqrt(radius / TOWN)
TOWN_SHARE = 0.9                          # the quay is at most this x the town's radius long
SHORTEST = 4.0                            # no harbour on a shorter stretch
QUAY = 1.3                                # its width before a shore (a town wall may stand on the shore)
RIVER_QUAY = 0.8                          # ... and in a river
RIVER_REACH = 0.45                        # piers end at this share of the river's width: clear of the far bank
PIER_GAP = 2.0                            # piers stand at least this far apart
BREAKWATER_FROM = 3                       # size from which the harbour has one (never on a river)
# What a city's harbour has besides, from these populations (small city, large
# city, metropolis): 1 a lighthouse at the harbour's mouth, 2 also a beacon
# across from it, 3 a great lighthouse; and cranes on the quay, a number
# between these (0 for a town that is no city).
CITY = (5_001, 12_001, 25_001)
CRANES = ((0, 0), (0, 1), (1, 2), (2, 4))
CRANE_GAP = 3.0
# One business of each of these stands by the harbour's entrance, the first
# nearest, where the town has one (ensure_row, row).
ROW = ("harbour-offices", "tax-and-customs-offices", "ship-chandlers", "taverns-restaurants", "warehouses",
       "fishmongers", "shipping-companies")
STEP = 0.5                                # sampling along the shore
FILL = 4.0                                # the quay levels out bays of the shore up to this deep
BRIDGE_ROOM = 1.0
RIVER_MOUTH = 0.8                         # a sea harbour keeps this clear of a river's banks


def plan(tags, trades, population=0):
    """{"kind", "size" (1-4), "piers", "city" (0-3, CITY)} or None without a harbour. tags: the
    settlement's; trades: how many businesses live from the water."""
    if tags & {"coastal", "delta", "island"}:
        kind = SEA
    elif "river" in tags:
        kind = RIVER
    elif "lake" in tags:
        kind = LAKE
    else:
        return None
    size = SIZE[kind] + ("port" in tags)
    low, high = PIERS[size]
    share = min(1.0, math.log1p(max(0, trades)) / math.log1p(MANY_TRADES))
    return {"kind": kind, "size": size, "piers": low + round((high - low) * share),
            "city": sum(population >= least for least in CITY)}


def quay_length(size, town_r):
    return min(TOWN_SHARE * town_r, LENGTH[size] * _growth(town_r))


def _growth(town_r):
    return max(1.0, math.sqrt(town_r / TOWN))


def cove(town_r, size):
    """Half the angle (degrees) of the bay through which an island town's
    harbour reaches the sea."""
    return min(70.0, math.degrees(math.atan((quay_length(size, town_r) / 2 + 10) / town_r)))


# --- geometry -------------------------------------------------------------------------

def _inside(polygons, x, y):
    """Whether a point lies in one of some convex polygons."""
    for poly in polygons:
        side = 0
        for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
            cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
            if abs(cross) < 1e-9:
                continue
            if side and (cross > 0) != (side > 0):
                break
            side = cross
        else:
            return True
    return False


def _near(polygons, x, y, reach):
    return [p for p in polygons if min(math.hypot(px - x, py - y) for px, py in p) < reach]


def _runs(mask):
    """[(first, last)] of the stretches of true values."""
    runs, start = [], None
    for k, value in enumerate(list(mask) + [False]):
        if value and start is None:
            start = k
        elif not value and start is not None:
            runs.append((start, k - 1))
            start = None
    return runs


def _hull(us, vs):
    """The upper hull of a shoreline, at the same places: the quay's straight front."""
    top = []
    for u, v in zip(us, vs):
        while len(top) >= 2 and ((top[-1][0] - top[-2][0]) * (v - top[-2][1])
                                 - (top[-1][1] - top[-2][1]) * (u - top[-2][0])) >= 0:
            top.pop()
        top.append((u, v))
    return np.interp(us, [p[0] for p in top], [p[1] for p in top])


def place(plan, town_r, shore, water, town, docks, course=None, river_width=0.0, bridges=(), walls=(),
          middle=(0.0, 0.0), detailed=True, rng=None):
    """The harbour's shapes, or None where no stretch of shore has room.

    shore: [((x, y), (x, y), towards the water (x, y), district number or
    None, is it the town's)] of the edges between land and water; water: the
    cells' polygons; town: [(polygon, district number)]; docks: numbers of the waterfront districts;
    course: the river; bridges: [[x, y, angle]]; walls: segments; middle:
    the market; detailed: with piers (a city drawn in blocks shows the
    outline only); rng: for the number of cranes.
    Returns {"kind", "size", "n" (piers), "quay", "area", "piers",
    "breakwater", "structures" [{"k": "lighthouse", "great-lighthouse",
    "beacon" or "crane", "x", "y", "a" (a crane's angle)}], "line" (the shore along the quay),
    "middle"}."""
    if plan["kind"] == RIVER:
        shapes = _on_river(plan, town_r, town, docks, course, river_width, bridges, walls, middle)
    else:
        shapes = _on_shore(plan, town_r, shore, water, town, docks, course, river_width, middle)
    if shapes is None:
        return None
    shapes["n"] = len(shapes["piers"])
    structures = _structures(plan.get("city", 0), shapes, rng)
    if not detailed:
        shapes["piers"] = []

    def tidy(points):
        return [[round(float(x), 2), round(float(y), 2)] for x, y in points]
    return {"kind": plan["kind"], "size": plan["size"], "n": shapes["n"],
            "quay": tidy(shapes["quay"]), "area": tidy(shapes["area"]), "line": tidy(shapes["line"]),
            "piers": [tidy(p) for p in shapes["piers"]],
            "structures": [{"k": key, "x": round(float(x), 2), "y": round(float(y), 2), **({"a": turn[0]} if turn else {})}
                           for key, (x, y), *turn in structures],
            "breakwater": [tidy(p) for p in shapes["breakwater"]], "middle": tidy([shapes["middle"]])[0]}


def _structures(city, shapes, rng):
    """[(kind, (x, y)) and for cranes the angle to the water]: lights at the ends of the breakwater, or on the
    outermost pier where there is none, and cranes on the quay."""
    if not city:
        return []
    found = []
    ends = [arm[-1] for arm in shapes["breakwater"]]
    if ends:
        found.append(("great-lighthouse" if city == 3 else "lighthouse", ends[0]))
        if city >= 2 and len(ends) > 1:
            found.append(("beacon", ends[1]))
    else:
        found.append(("beacon", shapes["piers"][-1][1]))
    quay = shapes["quay"]       # its front, then the shore back again
    half = len(quay) // 2
    low, high = CRANES[city]
    count = rng.randint(low, high) if rng else high
    count = min(count, max(low, int(sum(math.dist(a, b) for a, b in zip(quay[:half], quay[1:half])) / CRANE_GAP)))
    for number in range(count):
        k = round((half - 1) * (number + 0.5) / count)
        (x1, y1), (x2, y2) = quay[k], quay[-1 - k]
        # Turned so that its arm reaches over the water.
        found.append(("crane", (x1 * 0.65 + x2 * 0.35, y1 * 0.65 + y2 * 0.35),
                      round(math.degrees(math.atan2(y1 - y2, x1 - x2)), 1)))
    return found


def _on_shore(plan, town_r, shore, water, town, docks, course, river_width, middle):
    from engine.townmap import _distance_to_line

    length = quay_length(plan["size"], town_r)
    ours = [edge for edge in shore if edge[4]]
    if not ours:
        return None
    at_docks = [edge for edge in ours if edge[3] in docks]

    def mid(edge):
        return (edge[0][0] + edge[1][0]) / 2, (edge[0][1] + edge[1][1]) / 2

    # By the docks: the middle of their shore first; else nearest the market.
    if at_docks:
        aim = tuple(sum(mid(e)[k] for e in at_docks) / len(at_docks) for k in (0, 1))
    else:
        aim = middle
    order = sorted(ours, key=lambda e: (bool(at_docks) and e[3] not in docks, math.dist(mid(e), aim), mid(e)))
    best = None
    for edge in order[:24]:
        found = _stretch(mid(edge), length, shore, water, town, course, river_width)
        if found and (best is None or found["length"] > best["length"] + 1e-6):
            best = found
        if best and best["length"] >= 0.75 * length:
            break
    if best is None:
        return None

    us, front, line, world = best["us"], best["front"], best["shore"], best["world"]
    near = _near(water, *best["at"], length * 2 + 30)

    def wet(x, y):
        return _inside(near, x, y) and not (
            course and _distance_to_line(x, y, course) < river_width / 2 + RIVER_MOUTH)

    reach = PIER_LENGTH[plan["size"]] * _growth(town_r)
    span = us[-1] - us[0]
    count = max(1, min(plan["piers"], int(span / PIER_GAP)))
    top = float(max(front)) + reach
    centre, a = (us[0] + us[-1]) / 2, span / 2 + 1.5   # the breakwater: half an ellipse round the basin
    walled_in = plan["size"] >= BREAKWATER_FROM
    foot = float(min(front[0], front[-1]))
    piers = []
    for k in range(count):
        u = us[0] + span * (k + 0.5) / count
        v = float(np.interp(u, us, front))
        far = 0.0
        most = reach
        if walled_in:   # room for a ship between the pier and the breakwater
            most = min(reach, foot + (top + 2.5 - foot) * math.sqrt(max(0.0, 1 - ((u - centre) / (a - 1)) ** 2)) - 1.2 - v)
        while far + STEP / 2 <= most and wet(*world(u, v + far + STEP)):
            far += STEP / 2
        if far >= 1:
            piers.append([world(u, v - 0.1), world(u, v + far)])
    if not piers:
        return None
    breakwater = []
    if walled_in:
        for side, end in ((-1, 0), (1, -1)):
            arm = [world(us[end], float(front[end]) - QUAY / 2)]
            for degrees in range(0, 76, 5):
                turn = math.radians(degrees)
                point = world(centre + side * a * math.cos(turn), foot + (top + 2.5 - foot) * math.sin(turn))
                if wet(*point):
                    arm.append(point)
                elif len(arm) > 1:
                    break
            if len(arm) >= 8:
                breakwater.append(arm)
    quay = [world(u, v) for u, v in zip(us, front)] + [world(u, v) for u, v in zip(us[::-1], line[::-1])]
    area = [world(us[0], top), world(us[-1], top)] + [world(u, v) for u, v in zip(us[::-1], front[::-1])]
    return {"quay": quay, "area": area, "piers": piers, "breakwater": breakwater,
            "line": [world(u, v) for u, v in zip(us, line)],
            "middle": world((us[0] + us[-1]) / 2, (float(front[len(front) // 2]) + top) / 2)}


def _stretch(at, length, shore, water, town, course, river_width):
    """The stretch of shore round a point of it that a quay can take: the
    shoreline seen from the land, levelled out to a straight front."""
    from engine.townmap import _distance_to_line

    nx = ny = 0.0
    for a, b, (tx, ty), _number, _ours in shore:
        size = math.dist(a, b)
        if math.dist(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), at) <= length / 2 + 1:
            nx, ny = nx + tx * size, ny + ty * size
    size = math.hypot(nx, ny)
    if size < 1e-6:
        return None
    nx, ny = nx / size, ny / size
    ux, uy = ny, -nx

    def world(u, v):
        return at[0] + ux * u + nx * v, at[1] + uy * u + ny * v

    us = np.arange(-length / 2, length / 2 + 1e-6, STEP)
    line = np.full(len(us), -np.inf)
    for a, b, _to, _number, _ours in shore:
        (u1, v1), (u2, v2) = (((p[0] - at[0]) * ux + (p[1] - at[1]) * uy, (p[0] - at[0]) * nx + (p[1] - at[1]) * ny)
                              for p in (a, b))
        if u1 > u2:
            u1, v1, u2, v2 = u2, v2, u1, v1
        if u2 - u1 < 1e-9 or max(abs(v1), abs(v2)) > length:
            continue
        on = (us >= u1 - 1e-9) & (us <= u2 + 1e-9)
        line[on] = np.maximum(line[on], v1 + (v2 - v1) * (us[on] - u1) / (u2 - u1))
    near = _near(water, *at, length * 2 + 20)
    land = _near([poly for poly, _number in town], *at, length * 2 + 20)

    def usable(u, v):
        if not math.isfinite(v):
            return False
        x, y = world(u, v + QUAY + 0.5)
        return (_inside(near, x, y) and _inside(land, *world(u, v - 0.3))
                and not (course and _distance_to_line(x, y, course) < river_width / 2 + RIVER_MOUTH))

    middle = len(us) // 2
    run = next((r for r in _runs([usable(u, v) for u, v in zip(us, line)]) if r[0] <= middle <= r[1]), None)
    if run is None:
        return None
    first, last = run

    def fill(i, j):
        return float((_hull(us[i:j + 1], line[i:j + 1]) - line[i:j + 1]).max())

    while (last - first) * STEP > SHORTEST and fill(first, last) > FILL:
        if fill(first + 1, last) <= fill(first, last - 1):
            first += 1
        else:
            last -= 1
    if (last - first) * STEP < SHORTEST:
        return None
    us, line = us[first:last + 1], line[first:last + 1]
    front = _hull(us, line) + QUAY
    # The whole front in the water: no land juts out before it.
    if not all(_inside(near, *world(u, v + 0.3)) for u, v in zip(us, front)):
        return None
    return {"us": us, "shore": line, "front": front, "length": (last - first) * STEP, "world": world, "at": at}


def _on_river(plan, town_r, town, docks, course, width, bridges, walls, middle):
    from engine.townmap import _centroid, _segment_distances

    if not course:
        return None
    points = np.array(course, dtype=float)
    steps = np.hypot(*(points[1:] - points[:-1]).T)
    along = np.concatenate([[0], np.cumsum(steps)])
    s = np.arange(0, along[-1], STEP)
    xs, ys = np.interp(s, along, points[:, 0]), np.interp(s, along, points[:, 1])
    dx, dy = np.gradient(xs), np.gradient(ys)
    size = np.hypot(dx, dy)
    dx, dy = dx / size, dy / size
    cells = [poly for poly, _number in town]
    aims = [_centroid(poly) for poly, number in town if number in docks] or [middle]
    # A bridge reaches a little beyond the banks, along its road.
    spans = [((x - math.cos(math.radians(a)) * width, y - math.sin(math.radians(a)) * width),
              (x + math.cos(math.radians(a)) * width, y + math.sin(math.radians(a)) * width)) for x, y, a in bridges]
    wanted = quay_length(plan["size"], town_r)
    best = None
    for side in (1, -1):
        px, py = -dy * side, dx * side      # towards this bank

        def offset(d):
            return xs + px * d, ys + py * d

        bank = list(zip(*offset(width / 2 + 0.4)))
        quay = list(zip(*offset(width / 2 - RIVER_QUAY)))
        clear = np.minimum(np.array(_segment_distances(quay, spans)), np.array(_segment_distances(bank, spans)))
        off_wall = np.array(_segment_distances(quay, list(walls)))
        free = [math.hypot(x, y) < town_r * 1.6 and c > BRIDGE_ROOM and w > BRIDGE_ROOM and _inside(cells, x, y)
                for (x, y), c, w in zip(bank, clear, off_wall)]
        far = [min(math.dist(point, aim) for aim in aims) for point in bank]
        for first, last in _runs(free):
            room = int(min(wanted, (last - first) * STEP) / STEP)
            if room * STEP < SHORTEST:
                continue
            start = min(range(first, last - room + 1), key=lambda k: (far[k + room // 2], k))
            score = (room * STEP < 0.6 * wanted, far[start + room // 2], -side)
            if best is None or score < best[0]:
                best = (score, start, start + room, offset)
    if best is None:
        return None
    _score, i, j, offset = best

    def strip(d):
        x, y = offset(d)
        return list(zip(x[i:j + 1], y[i:j + 1]))

    land, front = strip(width / 2 + 0.25), strip(width / 2 - RIVER_QUAY)
    tips = strip(width / 2 - min(width * RIVER_REACH, RIVER_QUAY + PIER_LENGTH[plan["size"]]))
    count = max(1, min(plan["piers"], int((j - i) * STEP / PIER_GAP)))
    at = [round((len(front) - 1) * (k + 0.5) / count) for k in range(count)]
    return {"quay": front + land[::-1], "area": front + tips[::-1], "piers": [[front[k], tips[k]] for k in at],
            "breakwater": [], "line": strip(width / 2), "middle": tips[len(tips) // 2]}


# --- the businesses by the entrance ----------------------------------------------------

def ensure_row(placed, at):
    """Gives the harbour's district (index at) one business of each kind of
    ROW the town has, from the district with the most of them. placed:
    [{type slug: count}] per district, changed in place."""
    for slug in ROW:
        if placed[at].get(slug):
            continue
        donor = max(range(len(placed)), key=lambda i: (placed[i].get(slug, 0), -i))
        if not placed[donor].get(slug):
            continue
        placed[donor][slug] -= 1
        if not placed[donor][slug]:
            del placed[donor][slug]
        placed[at][slug] = 1
    placed[at] = dict(sorted(placed[at].items()))


def row(businesses, number):
    """The ids of the businesses that stand by the entrance, nearest first:
    of each kind the first in the harbour's district (number) that does not
    lie on a street of its trade. businesses: [(id, type slug, district
    number, on a street)]."""
    first = {}
    for key, slug, district, street in sorted(businesses):
        if slug in ROW and district == number and not street:
            first.setdefault(slug, key)
    return [first[slug] for slug in ROW if slug in first]


# --- words ----------------------------------------------------------------------------

NAMES = {
    SEA: ("Old Harbour", "Town Harbour", "Great Harbour", "Fishers' Harbour", "Merchants' Harbour", "Anchor Harbour",
          "Gull Harbour", "Lantern Harbour"),
    RIVER: ("Old Wharf", "Town Wharf", "River Wharf", "Boatmen's Wharf", "Merchants' Wharf", "Willow Wharf",
            "Heron Wharf", "Barge Wharf"),
    LAKE: ("Old Landing", "Town Landing", "Lake Landing", "Fishers' Landing", "Reed Landing", "Boatmen's Landing",
           "Heron Landing", "Willow Landing"),
}
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
WHERE = {SEA: "on the sea", RIVER: "on the river", LAKE: "on the lake"}
SIZES = {1: "A small landing", 2: "A harbour", 3: "A large harbour", 4: "A very large harbour"}
WORK = {
    SEA: ("Seagoing ships load and unload here.", "Fishing boats leave before dawn and land their catch by midday.",
          "Cargo is carried between the ships and the warehouses all day."),
    RIVER: ("Barges load and unload here.", "Goods from up and down the river come ashore here.",
            "Boatmen wait here for cargo and passengers."),
    LAKE: ("Fishing boats land their catch here in the morning.", "Boats carry people and goods across the lake.",
           "Nets hang to dry beside the water."),
}


def describe(seed, harbour, taken=()):
    """(name, description) of a placed harbour; taken: names already used in
    the town."""
    rng = make_rng(seed, "harbour")
    kind = harbour["kind"]
    names = [name for name in NAMES[kind] if name not in taken] or list(NAMES[kind])
    name = rng.choice(names)
    n = harbour["n"]
    piers = f"{NUMBERS[n] if n < len(NUMBERS) else n} pier{'' if n == 1 else 's'}"
    size = SIZES[harbour["size"]] if harbour["size"] != 2 or kind == RIVER else "A landing"
    text = f"{size} {WHERE[kind]} with a stone quay and {piers}."
    if harbour["breakwater"]:
        text += " A breakwater protects it from the waves."
    kinds = [row["k"] for row in harbour.get("structures") or ()]
    if "great-lighthouse" in kinds:
        text += " The great lighthouse at its mouth can be seen from far out at sea."
    elif "lighthouse" in kinds:
        text += " A lighthouse at the end of the breakwater shows ships the way in at night."
    elif "beacon" in kinds:
        text += " A light burns at the end of the last pier at night."
    cranes = kinds.count("crane")
    if cranes:
        text += (f" {NUMBERS[cranes].capitalize()} treadwheel cranes lift" if cranes > 1
                 else " A treadwheel crane lifts") + " heavy cargo."
    return name, f"{text} {rng.choice(WORK[kind])}"

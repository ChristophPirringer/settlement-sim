"""Plots, houses, open spaces and trees inside the town's blocks (map step 6).

Pure Python with seeded randomness (make_rng); no Django. Called by
engine/townmap.py for settlements whose people can be generated.

Medieval towns were built in burgage plots: narrow strips running back from
the street, the house at the front, a yard or garden behind. So each block
(a piece of a town cell, engine/townmap.py) is lined along every side with
plots of a usable width, wider in richer districts; what lies behind all the
plots is the block's court (gardens and trees where the district is rich,
yards where it is poor). Some blocks stay open instead: market squares with
stalls, squares and greens with a public well, parks with trees; how many
and which depends on the district's type and wealth. docs/generator-design.md,
"Town map", "Buildings and homes".
"""
import math

from engine.rng import make_rng, weighted_choice

METRES = 15.0                # metres per map unit: a town cell of 300 adults is about 2 hectares
PLOT_DEPTH = (0.75, 1.2)     # plot depth (map units), poorest to richest district: 11-18 m
PLOT_WIDTH_MIN = (0.28, 0.45)  # the narrowest plot, poorest to richest: 4-7 m
PLOT_WIDTH_MAX = (0.5, 1.0)    # the widest plot: 7.5-15 m
CORNER_MIN = 0.2             # a corner house needs this much room along both sides
DEPTH_SHARE = 0.42           # a plot is at most this share of its block's width deep
MERGE = 0.3                  # in a rich district two plots may be one (x wealth share above half)
# Open spaces: the share of a district's blocks left open, by district type
# (x 0.6 to 1.4 with wealth), and what kind they are.
SPACE_SHARE = {
    "market": 0.08, "patrician": 0.10, "temple": 0.10, "merchant": 0.06, "craft": 0.04, "docks": 0.04,
    "warehouse": 0.02, "garrison": 0.08, "university": 0.10, "slums": 0.02, "suburb": 0.08, "common": 0.05,
    "racial-quarter": 0.05, "castle": 0.08,
}
SPACE_DEFAULT = 0.05
VILLAGE_SPACE = 0.08
MARKETS = {"market": 2, "merchant": 1, "docks": 1}  # market squares a district may have besides the main one
SPACE_KINDS = {
    "market": {"market": 3, "square": 2}, "patrician": {"park": 3, "square": 1},
    "temple": {"green": 2, "square": 2}, "merchant": {"market": 2, "square": 2},
    "craft": {"square": 3, "green": 1}, "docks": {"square": 3, "market": 1}, "warehouse": {"square": 1},
    "garrison": {"square": 1}, "university": {"green": 3, "square": 1}, "slums": {"square": 1},
    "suburb": {"green": 3, "square": 1}, "common": {"square": 2, "green": 2},
    "racial-quarter": {"square": 2, "green": 1}, "castle": {"green": 1, "square": 1},
}
SPACE_KINDS_DEFAULT = {"square": 2, "green": 1}
TREES = {"green": 0.5, "park": 1.2, "garden": 0.9}   # trees per map unit^2
SURPLUS = 1.05               # a district with this much more street front than its plots need ...
SURPLUS_SHARE = 0.5          # ... turns up to this share of its blocks into gardens and orchards,
SURPLUS_RICH = 0.75          # a rich one already when its plots would be this much narrower than the widest
SMALLEST_TREE = 0.07         # its radius (map units): 1 m
GARDEN_SPREAD = 4.0          # gardens chosen this far apart where they can be (map units)
COURT_TREES = 0.8            # trees per map unit^2 in a rich court (x wealth share)
STALL = (0.2, 0.13, 0.45)    # market stall width, depth, spacing (map units): 3 x 2 m
STALL_GAP = 0.45             # share of the stall places left free
# The house on a plot by its household's wealth tier (0 poorest - 4
# richest): (share of the plot's depth it takes, share of its width left
# free at the sides). Poor houses fill their plot, terraced; rich ones stand
# free with a garden.
HOUSE_SHAPE = {0: (0.9, 0.0), 1: (0.8, 0.03), 2: (0.66, 0.08), 3: (0.55, 0.22), 4: (0.46, 0.32)}
SHOP_SHAPE = {"low": (0.85, 0.0), "high": (0.7, 0.1)}
EMPTY_SHAPE = (0.5, 0.25)    # a barn, stable, store or empty house
FRONT_USE = 0.75             # the share of the street front that plots really take (some meet a corner)
# The seats of the leading figures ("Where they sit"): their size, the
# smallest block (map units^2) and their building (share of the block's
# longest side, share of its width deep, the most depth), the gap round it.
SEAT_SIZES = {
    "town-halls-and-chanceries": "huge", "courts-of-law": "huge", "garrisons": "huge", "temples": "huge",
    "great-temples": "huge", "watch-houses": "large", "militia-halls": "large", "trading-houses": "large",
}
SEAT_BLOCK = {"huge": 3.0, "large": 2.0}
SEAT_SHAPE = {"huge": (0.85, 0.7, 2.6), "large": (0.6, 0.55, 1.5)}
SEAT_GAP = 0.12
SEAT_LONGEST = 2.2           # a seat's building is at most this many times as wide as deep
SEAT_YARDS = {"garrisons", "watch-houses", "militia-halls"}  # a paved yard, not a garden
MIN_PART = 0.2               # the narrowest wing, and how far it reaches at least (3 m)
HOUSE_GAP = 0.035            # at least this between a house and its plot's side (half a metre)


def _area(poly):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]))) / 2


def _signed(poly):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1])) / 2


def _centroid(poly):
    return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)


def _inside(poly, x, y):
    """Whether (x, y) lies inside a counter-clockwise convex polygon."""
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) < 0:
            return False
    return True


def _ccw(poly):
    poly = [tuple(p) for p in poly]
    return poly if _signed(poly) > 0 else poly[::-1]


def _width(poly):
    """The narrowest width of a convex polygon."""
    best = math.inf
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 1e-9:
            continue
        far = max(abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) / length for x, y in poly)
        best = min(best, far)
    return best


def _inset(poly, d):
    """A convex polygon moved inwards by d on every side, or None when
    nothing is left."""
    n = len(poly)
    lines = []
    for k in range(n):
        (x1, y1), (x2, y2) = poly[k], poly[(k + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 1e-9:
            continue
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        nx, ny = -uy, ux  # inwards for a counter-clockwise polygon
        lines.append((x1 + nx * d, y1 + ny * d, ux, uy))
    out = []
    for k in range(len(lines)):
        ax, ay, aux, auy = lines[k - 1]
        bx, by, bux, buy = lines[k]
        cross = aux * buy - auy * bux
        if abs(cross) < 1e-9:
            continue
        t = ((bx - ax) * buy - (by - ay) * bux) / cross
        out.append((ax + aux * t, ay + auy * t))
    if len(out) < 3 or _signed(out) <= 0:
        return None
    # An edge that turned round means the polygon was too narrow there.
    if len(out) != len(lines):
        return None
    for (p, q), line in zip(zip(out, out[1:] + out[:1]), lines):
        if (q[0] - p[0]) * line[2] + (q[1] - p[1]) * line[3] <= 0:
            return None
    return out


def _trim(poly, d):
    """Like _inset, also where a short side vanishes on the way: the
    polygon cut back by d from every side, or None when nothing is left."""
    out = list(poly)
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 1e-9:
            continue
        nx, ny = (y1 - y2) / length, (x2 - x1) / length

        def room(p):
            return (p[0] - x1) * nx + (p[1] - y1) * ny - d

        kept = []
        for p, q in zip(out, out[1:] + out[:1]):
            a, b = room(p), room(q)
            if a >= 0:
                kept.append(p)
            if a * b < 0:
                t = a / (a - b)
                kept.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        # Cuts that meet in one point leave it twice.
        out = [p for p, before in zip(kept, kept[-1:] + kept[:-1]) if math.dist(p, before) > 1e-6]
        if len(out) < 3:
            return None
    return out if _signed(out) > 1e-6 else None


def _edges(poly, depth):
    """The sides of a block that can carry plots: [(start point, unit
    vector, inward normal, usable start, usable length)]. Near a corner a
    side gives way to its neighbour (by depth / tan(half the corner's
    angle))."""
    n = len(poly)
    sides = []
    for k in range(n):
        (x1, y1), (x2, y2) = poly[k], poly[(k + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 1e-9:
            sides.append(None)
            continue
        sides.append(((x1, y1), ((x2 - x1) / length, (y2 - y1) / length), length))
    out = []
    for k in range(n):
        if sides[k] is None:
            continue
        start, (ux, uy), length = sides[k]

        def margin(other):
            if other is None:
                return depth
            _s, (vx, vy), _l = other
            # The corner's inner angle from the turn between the two sides.
            turn = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
            inner = math.pi - abs(turn)
            return min(length * 0.45, depth / max(math.tan(inner / 2), 0.2))

        before = margin(sides[k - 1])
        after = margin(sides[(k + 1) % n])
        usable = length - before - after
        out.append((start, (ux, uy), (-uy, ux), before, usable, after))
    return out


def _corners(poly, sides, depth):
    """Corner houses: where two sides meet, the piece the plots of both
    leave free. [(q, width, depth)] with q = corner, along the next side,
    inner point, back along the previous side."""
    out = []
    n = len(sides)
    for k in range(n):
        prev, nxt = sides[k - 1], sides[k]
        (sx, sy), (ux, uy), (nx, ny), before, _usable, _after = nxt
        _ps, (vx, vy), _pn, _pb, _pu, after = prev
        if before < CORNER_MIN or after < CORNER_MIN:
            continue
        a = (sx + ux * before, sy + uy * before)
        b = (sx - vx * after, sy - vy * after)
        c = (a[0] + nx * depth, a[1] + ny * depth)
        out.append(([sx, sy, a[0], a[1], c[0], c[1], b[0], b[1]], before, after))
    return out


def _rect(start, u, n, a, b, depth):
    """The rectangle on a side from a to b along it, depth deep: front-left,
    front-right, back-right, back-left."""
    (sx, sy), (ux, uy), (nx, ny) = start, u, n
    x0, y0, x1, y1 = sx + ux * a, sy + uy * a, sx + ux * b, sy + uy * b
    return [(x0, y0), (x1, y1), (x1 + nx * depth, y1 + ny * depth), (x0 + nx * depth, y0 + ny * depth)]


def _steps(limit, step=0.04):
    """0, step, 2 step, ... while a corner house of CORNER_MIN still fits
    before limit: where a corner house may begin."""
    value = 0.0
    while value <= limit - CORNER_MIN + 1e-9:
        yield value
        value += step


def _box(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _boxes_meet(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _fits(block, poly, slack=1e-6):
    """Whether a polygon lies inside a counter-clockwise convex block."""
    for (x1, y1), (x2, y2) in zip(block, block[1:] + block[:1]):
        length = math.hypot(x2 - x1, y2 - y1) or 1.0
        for x, y in poly:
            if ((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) / length < -slack:
                return False
    return True


def _overlap(a, b, slack=1e-4):
    """Whether two convex polygons overlap by more than a hair (separating
    axes): touching along an edge is not overlapping."""
    for poly in (a, b):
        for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
            length = math.hypot(x2 - x1, y2 - y1)
            if length < 1e-12:
                continue
            ax, ay = (y1 - y2) / length, (x2 - x1) / length
            pa = [ax * x + ay * y for x, y in a]
            pb = [ax * x + ay * y for x, y in b]
            if min(max(pa), max(pb)) - max(min(pa), min(pb)) <= slack:
                return False
    return True


def _scatter(rng, poly, count, spacing, radius, ground=None):
    """Up to `count` trees inside a polygon, not too close together; their
    crowns stay on the ground (the polygon unless given)."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    trees = []
    for _ in range(count * 8):
        if len(trees) >= count:
            break
        x, y = rng.uniform(min(xs), max(xs)), rng.uniform(min(ys), max(ys))
        if _inside(poly, x, y) and all(math.hypot(x - a, y - b) >= spacing for a, b, _r in trees):
            trees.append((x, y, radius * rng.uniform(0.75, 1.25)))
    return [tree for tree in (_grown(ground or poly, *tree) for tree in trees) if tree]


def _grown(ground, x, y, r):
    """A tree moved off the sides of its ground, or smaller where there is
    no room for it; None where not even a bush fits."""
    def gaps():
        for (x1, y1), (x2, y2) in zip(ground, ground[1:] + ground[:1]):
            length = math.hypot(x2 - x1, y2 - y1)
            if length > 1e-9:
                nx, ny = (y1 - y2) / length, (x2 - x1) / length
                yield (x - x1) * nx + (y - y1) * ny, nx, ny

    for _ in range(4):
        gap, nx, ny = min(gaps())
        if gap >= r:
            return x, y, r
        x, y = x + nx * (r - gap), y + ny * (r - gap)
    r = min(gaps())[0]
    return (x, y, r) if r >= SMALLEST_TREE else None


def _beside(rect, x, y):
    """How far a point lies from a rectangle (0 inside)."""
    if _inside(rect, x, y):
        return 0.0
    best = math.inf
    for (x1, y1), (x2, y2) in zip(rect, rect[1:] + rect[:1]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ((dx * dx + dy * dy) or 1e-12)))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


def _stalls(rng, poly):
    """Market stalls in rows inside a square: [(x, y, angle)]."""
    inner = _inset(poly, 0.2)
    if not inner:
        return []
    width, depth, step = STALL
    (x1, y1), (x2, y2) = max(zip(inner, inner[1:] + inner[:1]),
                             key=lambda e: math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1]))
    angle = math.atan2(y2 - y1, x2 - x1)
    ux, uy, nx, ny = math.cos(angle), math.sin(angle), -math.sin(angle), math.cos(angle)
    cx, cy = _centroid(inner)
    stalls = []
    reach = max(math.hypot(x - cx, y - cy) for x, y in inner)
    k = int(reach / step) + 1
    for i in range(-k, k + 1):
        for j in range(-k, k + 1):
            if rng.random() < STALL_GAP or abs(i) + abs(j) <= 1:  # gaps, and the well in the middle
                continue
            x, y = cx + ux * i * step + nx * j * step * 1.6, cy + uy * i * step + ny * j * step * 1.6
            corners = [(x + ux * a * width / 2 + nx * b * depth / 2, y + uy * a * width / 2 + ny * b * depth / 2)
                       for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            if all(_inside(inner, px, py) for px, py in corners):
                stalls.append((x, y, math.degrees(angle)))
    return stalls


def furnish(seed, blocks, districts, targets, block_road, fixed=(), seats=None, spare=(), peoples=None):
    """Plots, open spaces, courts and trees for the blocks.

    blocks: [(district number or None, block polygon)]; districts: {number:
    {"type", "wealth"}} (empty for a settlement without districts);
    targets: {number: plots wanted} (engine/townmap.py lot_targets);
    block_road: [distance of each block to a main road or the market];
    fixed: blocks that never become open spaces (the ring of the market);
    seats: {number: [business type slug]}: the seats of the leading
    figures (SEAT_SIZES), each given a block of its own first;
    peoples: {type slug: {"size": "large" or "huge", "park": bool}}: the
    buildings of the peoples among the seats, which are treated like them;
    spare: [(district number or None, polygon)]: ground without houses
    (left empty, or on the river bank), drawn as gardens.
    Returns {"lots": [{"d", "q" (front-left, front-right, back-right,
    back-left as 8 numbers), "w", "dp", "a", "seat": slug (a seat's
    building)}], "spaces": [{"d", "k",
    "p", "well", "stalls"}], "courts": [{"d", "p", "g"}], "trees": [[x, y, r]]}.
    """
    rng = make_rng(seed, "town map", "plots")
    by_district = {}
    for k, (number, poly) in enumerate(blocks):
        by_district.setdefault(number, []).append(k)
    spaces, open_blocks = [], set()
    trees = []
    # The seats of power first: each a block near the main roads or the
    # market, with one large building and a yard or garden.
    seat_lots, seat_courts = [], []
    seat_rng = make_rng(seed, "town map", "seats")
    for number in sorted(seats or {}, key=lambda n: (n is None, n or 0)):
        members = by_district.get(number, [])
        for slug in seats[number]:
            own = (peoples or {}).get(slug)
            size = own["size"] if own else SEAT_SIZES.get(slug)
            yard = not own["park"] if own else slug in SEAT_YARDS
            if not size:
                continue
            smallest = SEAT_BLOCK[size]
            options = sorted((k for k in members if k not in open_blocks and _area(blocks[k][1]) >= smallest),
                             key=lambda k: (block_road[k] + seat_rng.uniform(0, 1.5) - (0.9 if size == "huge" else 0.2) * _area(blocks[k][1]), k))
            for k in options:
                poly = _ccw(blocks[k][1])
                rect = _seat_rect(poly, size)
                if not rect:
                    continue
                open_blocks.add(k)
                width = math.dist(rect[0], rect[1])
                depth = math.dist(rect[1], rect[2])
                seat_lots.append({"d": number, "q": [round(v, 3) for p in rect for v in p], "w": round(width, 3),
                                  "dp": round(depth, 3), "a": round(width * depth, 3), "seat": slug})
                ground = _inset(poly, 0.05) or poly
                seat_courts.append({"d": number, "p": [[round(x, 2), round(y, 2)] for x, y in ground],
                                    "g": not yard})
                if not yard:
                    trees += [t for t in _scatter(seat_rng, ground, round(_area(poly) * (1.6 if own else 0.5)), 0.3, 0.16)
                              if _beside(rect, t[0], t[1]) > t[2]]
                break
    for number in sorted(by_district, key=lambda n: (n is None, n or 0)):
        members = by_district[number]
        info = districts.get(number, {})
        kind = info.get("type")
        share = SPACE_SHARE.get(kind, SPACE_DEFAULT) if districts else VILLAGE_SPACE
        share *= 0.6 + 0.8 * info.get("wealth", 50) / 100
        count = round(len(members) * share)
        if count == 0 and len(members) >= 4 and rng.random() < len(members) * share * 2:
            count = 1
        kinds = SPACE_KINDS.get(kind, SPACE_KINDS_DEFAULT)
        markets = MARKETS.get(kind, 0) if districts else 0
        free = [k for k in members if k not in fixed and k not in open_blocks]
        for _ in range(min(count, max(0, len(free) - 2))):
            what = weighted_choice(rng, kinds)
            if what == "market":
                if markets <= 0:
                    what = "square"
                markets -= 1
            if what in ("market", "square"):
                # Squares open onto the busy streets.
                free.sort(key=lambda k: (block_road[k] + rng.uniform(0, 3), k))
                k = free.pop(0)
            else:
                k = free.pop(rng.randrange(len(free)))
            open_blocks.add(k)
            poly = _ccw(blocks[k][1])
            space = {"d": number, "k": what, "p": [[round(x, 2), round(y, 2)] for x, y in poly],
                     "well": None, "stalls": []}
            mid = _centroid(poly)
            if what in ("market", "square", "green") or rng.random() < 0.5:
                space["well"] = [round(mid[0], 2), round(mid[1], 2)]
            if what == "market":
                space["stalls"] = [[round(x, 2), round(y, 2), round(a, 1)] for x, y, a in _stalls(rng, poly)]
            if what in TREES:
                inner = _inset(poly, 0.15) or poly
                count_trees = max(1, round(_area(poly) * TREES[what]))
                trees += _scatter(rng, inner, count_trees, 0.3, 0.2 if what == "park" else 0.17, poly)
                if space["well"]:
                    trees = [t for t in trees if math.hypot(t[0] - mid[0], t[1] - mid[1]) > t[2] + 0.12]
            spaces.append(space)

    # Plots: first how much street front each district has, then a plot
    # width that gives it about the plots it needs.
    plans = {}
    frontage = {}
    for number, members in by_district.items():
        wealth = districts.get(number, {}).get("wealth", 50) / 100
        depth = PLOT_DEPTH[0] + (PLOT_DEPTH[1] - PLOT_DEPTH[0]) * wealth
        for k in members:
            if k in open_blocks:
                continue
            poly = _ccw(blocks[k][1])
            d = min(depth, DEPTH_SHARE * _width(poly))
            every = _edges(poly, d)
            sides = [side for side in every if side[4] > 0.15]
            corners = _corners(poly, every, d) if len(every) == len(poly) else []
            plans[k] = (poly, d, sides, corners)
            frontage[number] = frontage.get(number, 0) + FRONT_USE * (sum(side[4] for side in sides) + sum(
                c[1] for c in corners))
    def garden(number, poly):
        nonlocal trees
        spaces.append({"d": number, "k": "garden", "p": [[round(x, 2), round(y, 2)] for x, y in poly],
                       "well": None, "stalls": []})
        inner = _inset(poly, 0.15) or poly
        trees += _scatter(rng, inner, max(1, round(_area(poly) * TREES["garden"])), 0.32, 0.17, poly)

    # Ground without houses: gardens and orchards.
    for number, poly in spare:
        poly = _ccw(poly)
        if _area(poly) >= 0.3:
            garden(number, poly)
    # Too much street front for the plots a district needs (poor and outer
    # districts, and rich ones that would rather have gardens than narrow
    # plots): some of its blocks become gardens and orchards, as inside
    # many medieval walls. They are spread out: each the block farthest
    # from the gardens and greens so far, off the main roads.
    greens = [_centroid(_ccw(blocks[k][1])) for k in open_blocks]
    greens += [_centroid(sp["p"]) for sp in spaces if sp["k"] in ("garden", "green", "park")]
    for number in sorted(by_district, key=lambda n: (n is None, n or 0)):
        members = by_district[number]
        wealth = districts.get(number, {}).get("wealth", 50) / 100
        low = PLOT_WIDTH_MIN[0] + (PLOT_WIDTH_MIN[1] - PLOT_WIDTH_MIN[0]) * wealth
        high = PLOT_WIDTH_MAX[0] + (PLOT_WIDTH_MAX[1] - PLOT_WIDTH_MAX[0]) * wealth
        rich = max(0.0, wealth - 0.5) * 2
        enough = high - (high - max(low, high * SURPLUS_RICH)) * rich
        need = enough * max(1, targets.get(number, 1)) * SURPLUS
        candidates = ([k for k in members if k in plans and k not in fixed and block_road[k] > 0.8]
                      or [k for k in members if k in plans and k not in fixed])
        for _ in range(int(len(members) * SURPLUS_SHARE)):
            if frontage.get(number, 0) <= need or not candidates:
                break

            def spread(k):
                mid = _centroid(plans[k][0])
                gap = min((math.dist(mid, g) for g in greens), default=GARDEN_SPREAD * 2)
                return (min(gap, GARDEN_SPREAD * 2) + 0.4 * min(block_road[k], 4) + rng.uniform(0, 1), -k)

            k = max(candidates, key=spread)
            candidates.remove(k)
            poly, _d, sides, corners = plans.pop(k)
            frontage[number] -= FRONT_USE * (sum(side[4] for side in sides) + sum(c[1] for c in corners))
            open_blocks.add(k)
            greens.append(_centroid(poly))
            garden(number, poly)
    width = {}
    for number in by_district:
        wealth = districts.get(number, {}).get("wealth", 50) / 100
        low = PLOT_WIDTH_MIN[0] + (PLOT_WIDTH_MIN[1] - PLOT_WIDTH_MIN[0]) * wealth
        high = PLOT_WIDTH_MAX[0] + (PLOT_WIDTH_MAX[1] - PLOT_WIDTH_MAX[0]) * wealth
        wanted = frontage.get(number, 0) / max(1, targets.get(number, 1))
        width[number] = max(low, min(high, wanted))
    lots, courts = seat_lots, seat_courts
    for k in sorted(plans):
        number = blocks[k][0]
        poly, d, sides, corners = plans[k]
        wealth = districts.get(number, {}).get("wealth", 50) / 100
        w = width[number]
        # Every plot is a rectangle on its side of the block. One that would
        # leave the block or overlap a plot of another side (near a sharp
        # corner) is left out; the longest sides are lined first.
        every = _edges(poly, d)
        placed = []

        def free(rect):
            box = _box(rect)
            return _fits(poly, rect) and not any(
                _boxes_meet(box, other_box) and _overlap(rect, other) for other, other_box in placed)

        def add(rect, value, corner=False):
            placed.append((rect, _box(rect)))
            row = {"d": number, "q": [round(v, 3) for p in rect for v in p], "w": round(value, 3),
                   "dp": round(d, 2), "a": round(value * d, 2)}
            if corner:
                row["c"] = 1
            lots.append(row)

        merge = MERGE * max(0.0, wealth - 0.5) * 2
        for (sx, sy), (ux, uy), (nx, ny), start, usable, _after in sorted(sides, key=lambda side: -side[4]):
            n = int(usable / w + 0.4)
            if n < 1:
                continue
            step = usable / n
            merged = []
            for value in [step] * n:
                if merged and rng.random() < merge and merged[-1] <= step * 1.01:
                    merged[-1] += value
                else:
                    merged.append(value)
            offset = start
            for value in merged:
                rect = _rect((sx, sy), (ux, uy), (nx, ny), offset, offset + value, d)
                if free(rect):
                    add(rect, value)
                offset += value
        # Corner houses: where two sides meet, the widest rectangle along
        # either side that fits between the plots of both.
        if len(every) == len(poly):
            for k in range(len(every)):
                prev, nxt = every[k - 1], every[k]
                options = []
                (sx, sy), u, nrm, before, _usable, _after = nxt
                for a in _steps(before):
                    rect = _rect((sx, sy), u, nrm, a, before, d)
                    if free(rect):
                        options.append((before - a, rect))
                        break
                (px, py), pu, pn, _before, p_usable, after = prev
                length = _before + p_usable + after
                for b in _steps(after):
                    rect = _rect((px, py), pu, pn, length - after, length - b, d)
                    if free(rect):
                        options.append((after - b, rect))
                        break
                if options:
                    value, rect = max(options, key=lambda option: option[0])
                    if value >= CORNER_MIN:
                        add(rect, value, corner=True)
        inner = _inset(poly, d)
        if inner and _area(inner) > 0.05:
            # Rich courts are gardens; large ones, even in a poor district,
            # kitchen gardens and orchards more often than bare yards.
            room = _area(inner)
            garden = rng.random() < 0.2 + 0.8 * wealth + 0.15 * room
            courts.append({"d": number, "p": [[round(x, 2), round(y, 2)] for x, y in inner], "g": garden})
            if garden and (wealth > 0.35 or room > 2):
                count_trees = round(room * COURT_TREES * max(wealth, 0.4) + rng.random())
                trees += _scatter(rng, _inset(inner, 0.08) or inner, count_trees, 0.28, 0.16, inner)
    return {"lots": lots, "spaces": spaces, "courts": courts,
            "trees": [[round(x, 2), round(y, 2), round(r, 2)] for x, y, r in trees]}


def _seat_rect(poly, size):
    """The building of a seat on its block: a rectangle on the block's
    longest side, as wide and deep as SEAT_SHAPE allows and the block
    holds, or None."""
    inner = _inset(poly, SEAT_GAP)
    if not inner:
        return None
    n = len(inner)
    k = max(range(n), key=lambda i: math.dist(inner[i], inner[(i + 1) % n]))
    (x1, y1), (x2, y2) = inner[k], inner[(k + 1) % n]
    length = math.dist((x1, y1), (x2, y2))
    u = ((x2 - x1) / length, (y2 - y1) / length)
    normal = (-u[1], u[0])
    front, share, most = SEAT_SHAPE[size]
    width = _width(inner)
    for shrink in (1.0, 0.85, 0.7, 0.55, 0.45):
        depth = min(most, width * share) * (shrink if shrink < 0.85 else 1.0)
        span = min(length * front * shrink, depth * SEAT_LONGEST)
        start = (length - span) / 2
        rect = _rect((x1, y1), u, normal, start, start + span, depth)
        if span >= MIN_PART * 3 and depth >= MIN_PART * 3 and _fits(inner, rect):
            return rect
    return None


def house_tier(rank):
    """A household's tier, 0 (poorest) to 4 (richest), from its wealth rank
    in the settlement (0-1)."""
    return min(4, int(rank * 5))


def house_shape(lot, tier, kind, index, seed):
    """The house on a plot: {"house": its main rectangle, "parts": [main,
    wings...] (all rectangles square to the street), "ground": "yard" |
    "kitchen" | "garden", "tree": (x, y, r) or None, "width", "depth"} (map
    units). kind: "home", "shop", "tenement" or "empty".

    Houses keep at least HOUSE_GAP from their neighbours on both sides.
    Larger houses may have a wing behind (an L), the richest two (a U);
    some middling houses a narrow lean-to at the back."""
    if kind == "shop":
        share, side = SHOP_SHAPE["high" if tier >= 3 else "low"]
    elif kind == "empty":
        share, side = EMPTY_SHAPE
    else:
        share, side = HOUSE_SHAPE[0 if kind == "tenement" else tier]
    rng = make_rng(seed, "house", index)
    share = max(0.3, min(0.95, share + rng.uniform(-0.05, 0.05)))
    x0, y0, x1, y1, x2, y2, x3, y3 = lot["q"]
    w = math.hypot(x1 - x0, y1 - y0) or 1e-9
    d = math.hypot(x3 - x0, y3 - y0) or 1e-9
    ux, uy = (x1 - x0) / w, (y1 - y0) / w
    # Exactly square to the street side (the stored corners are rounded),
    # pointing into the plot.
    nx, ny = -uy, ux
    if nx * (x3 - x0) + ny * (y3 - y0) < 0:
        nx, ny = uy, -ux
    gap = min(max(w * side / 2, HOUSE_GAP), w * 0.3)
    depth = d * share

    def rect(a, b, front, back):
        """The rectangle from a to b across the plot, front to back deep."""
        return [(x0 + ux * a + nx * front, y0 + uy * a + ny * front),
                (x0 + ux * b + nx * front, y0 + uy * b + ny * front),
                (x0 + ux * b + nx * back, y0 + uy * b + ny * back),
                (x0 + ux * a + nx * back, y0 + uy * a + ny * back)]

    house = rect(gap, w - gap, 0, depth)
    inner = w - 2 * gap
    behind = d - depth
    wings = 0
    if kind in ("home", "shop") and inner >= 2 * MIN_PART:
        if tier >= 4 and rng.random() < 0.45:
            wings = 2
        elif tier >= 3 and rng.random() < 0.6 or kind == "shop" and rng.random() < 0.4:
            wings = 1
        elif tier == 2 and rng.random() < 0.3:
            wings = -1  # a lean-to
    # Wings behind the main block: (from, to) across the plot. Each is at
    # least MIN_PART across and reaches at least MIN_PART behind the house;
    # the yard between the two wings of a U is at least MIN_PART wide.
    reach = depth + behind * (0.45 if wings == -1 else rng.uniform(0.45, 0.7)) if wings else depth
    across = inner * (0.3 if wings == -1 else rng.uniform(0.32, 0.45)) if wings else 0.0
    across = max(across, MIN_PART)
    if wings == 2 and inner - 2 * across < MIN_PART:
        wings = 1  # too narrow for a U: an L
    if wings and (reach - depth < MIN_PART or across > inner - MIN_PART):
        wings = 0  # no room behind or beside it
    spans = []
    if wings == 2:
        spans = [(gap, gap + across), (w - gap - across, w - gap)]
    elif wings:
        spans = [(gap, gap + across)] if rng.random() < 0.5 else [(w - gap - across, w - gap)]
    parts = [house] + [rect(a, b, depth, reach) for a, b in spans]
    outline = [_local(x0, y0, ux, uy, nx, ny, a, b) for a, b in _outline(gap, w - gap, depth, reach, spans)]
    ground = "garden" if tier >= 3 and kind in ("home", "shop") else "kitchen" if tier == 2 else "yard"
    tree = None
    if ground == "garden" and behind > 0.35:
        # In the garden: beside or between the wings, or behind them where
        # there is more room.
        left, right = gap, w - gap
        for a, b in spans:
            if a <= gap + 1e-9:
                left = b
            else:
                right = a
        most = min(inner * 0.3, behind * 0.25)
        beside = min(most, (right - left) * 0.42)
        after = min(most, (d - reach) * 0.42) if spans else 0.0
        across, deep, radius = max(((left + right) / 2, d - behind * 0.3, beside), (w / 2, (d + reach) / 2, after),
                                   key=lambda spot: spot[2])
        tree = (*_local(x0, y0, ux, uy, nx, ny, across, deep), radius)
    return {"house": house, "outline": outline, "parts": parts, "ground": ground, "tree": tree, "width": inner,
            "depth": depth, "plot_depth": d}


def _local(x0, y0, ux, uy, nx, ny, a, b):
    """The point a across and b deep on a plot."""
    return x0 + ux * a + nx * b, y0 + uy * a + ny * b


def _outline(left, right, depth, reach, spans):
    """One outline for the main block (left to right across, 0 to depth
    deep) and its wings behind it ((from, to) across, depth to reach), in
    plot coordinates (across, deep), counter-clockwise from the front
    left: no inner lines where the parts meet."""
    points = [(left, 0.0), (right, 0.0)]
    wings = sorted(spans, key=lambda span: -span[1])
    if wings and wings[0][1] >= right - 1e-9:
        points.append((right, reach))
        a, _b = wings.pop(0)
        points.append((a, reach))
        if a > left + 1e-9:
            points.append((a, depth))
    else:
        points.append((right, depth))
    for a, b in wings:
        points += [(b, depth), (b, reach), (a, reach)]
        if a > left + 1e-9:
            points.append((a, depth))
    if points[-1][0] > left + 1e-9:
        points.append((left, depth))
    return points

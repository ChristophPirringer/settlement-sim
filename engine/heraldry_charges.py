"""The charges of the coats of arms (engine/heraldry.py): every kind has
several drawings (variants), so two arms with trees need not show the same
tree. Pure Python.

A charge is drawn in its own frame, about 100 units across around 0, 0 (y
downwards), and is a list of parts (role, path, width):
  "f"  filled with the charge's tincture, outlined;
  "l"  a dark line (detail);
  "d"  filled dark (eyes, doors);
  "u"  filled with the tincture under the charge (holes);
  "w"  filled white-ish (tusks, teeth), outlined;
  "b"  a thick line of the tincture, outlined (stems, handles, antlers);
  "#rrggbb"  filled with that colour, outlined (a fountain's water).
Paths use only absolute M, L, H, V, C, Q, A and Z, so transform() can move,
turn and mirror them.
"""
import math
import re

from .drawing import f_, smooth


# --- Paths ------------------------------------------------------------------------------------

def _p(points, closed=True):
    return "M" + "L".join(f"{f_(x)} {f_(y)}" for x, y in points) + ("Z" if closed else "")


def _s(points, closed=True):
    return smooth(points, closed)


def _mir(points):
    return [(-x, y) for x, y in points]


def _sym(half):
    """A closed smooth shape from its right half, top middle to bottom middle."""
    return _s(half + _mir(half[-2:0:-1]))


def _symp(half):
    return _p(half + _mir(half[-2:0:-1]))


def _rot(points, degrees, cx=0.0, cy=0.0):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in points]


def _move(points, dx, dy, k=1.0):
    return [(dx + x * k, dy + y * k) for x, y in points]


def _circle(x, y, r):
    arc = f"A{f_(r)} {f_(r)} 0 0 1 "
    return f"M{f_(x - r)} {f_(y)}{arc}{f_(x)} {f_(y - r)}{arc}{f_(x + r)} {f_(y)}{arc}{f_(x)} {f_(y + r)}{arc}{f_(x - r)} {f_(y)}Z"


def _ring(x, y, r, n=40, start=0.0, end=360.0):
    return [(x + r * math.cos(math.radians(start + (end - start) * i / n)),
             y + r * math.sin(math.radians(start + (end - start) * i / n))) for i in range(n + 1)]


def _star(x, y, points, out, inner, turn=-90.0):
    corners = []
    for i in range(points * 2):
        r = out if i % 2 == 0 else inner
        a = math.radians(turn + i * 180 / points)
        corners.append((x + r * math.cos(a), y + r * math.sin(a)))
    return _p(corners)


def _chain(*pieces):
    """One path of smooth ("s") and straight ("p") runs, each going on from
    the last one's end."""
    out = []
    for kind, points in pieces:
        if kind == "p":
            out.append(("M" if not out else "L") + "L".join(f"{f_(x)} {f_(y)}" for x, y in points))
        else:
            d = smooth(points)
            out.append(d if not out else "L" + d[1:])
    return "".join(out) + "Z"


_TOKENS = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?")
_SIZES = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "A": 7, "Z": 0}


def transform(d, x=0.0, y=0.0, k=1.0, turn=0.0, flip=False):
    """The path mirrored (flip: left to right), turned by turn degrees, grown
    k times and moved to x, y. Only absolute commands."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))

    def at(px, py):
        px = -px if flip else px
        return f"{f_(x + k * (px * c - py * s))} {f_(y + k * (px * s + py * c))}"

    out, tokens, i, command, here = [], _TOKENS.findall(d), 0, "", (0.0, 0.0)
    start = here
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command == "Z":
                out.append("Z")
                here = start
            continue
        values = [float(v) for v in tokens[i:i + _SIZES[command]]]
        i += _SIZES[command]
        if command == "H":
            here = (values[0], here[1])
            out.append("L" + at(*here))
        elif command == "V":
            here = (here[0], values[0])
            out.append("L" + at(*here))
        elif command == "A":
            rx, ry, angle, large, sweep, ex, ey = values
            angle = (-angle if flip else angle) + turn
            sweep = 1 - int(sweep) if flip else int(sweep)
            here = (ex, ey)
            out.append(f"A{f_(rx * k)} {f_(ry * k)} {f_(angle)} {int(large)} {sweep} {at(ex, ey)}")
        else:
            pairs = list(zip(values[::2], values[1::2]))
            here = pairs[-1]
            if command == "M":
                start = here
            out.append(command + " ".join(at(a, b) for a, b in pairs))
    return "".join(out)


def moved(parts, x=0.0, y=0.0, k=1.0, turn=0.0, flip=False):
    """Parts transformed as a whole (transform()); widths grow with k."""
    return [(role, transform(d, x, y, k, turn, flip), width * k) for role, d, width in parts]


def F(d):
    return ("f", d, 0)


def L(d, width=1.0):
    return ("l", d, width)


def D(d):
    return ("d", d, 0)


def U(d):
    return ("u", d, 0)


def W(d):
    return ("w", d, 0)


def B(d, width):
    return ("b", d, width)


def C(colour, d):
    return (colour, d, 0)


# --- Plants -----------------------------------------------------------------------------------

def _lumps(x, y, r, bumps, depth, start=-90.0):
    points = []
    for i in range(bumps * 2):
        a = math.radians(start + i * 180 / bumps)
        rr = r + (depth if i % 2 == 0 else -depth * 0.4)
        points.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    return _s(points)


def tree(v):
    if v == 0:  # an oak: a round, lumpy crown on a short trunk
        trunk = _p([(-6, 8), (6, 8), (7, 32), (17, 44), (-17, 44), (-7, 32)])
        return [F(trunk), F(_lumps(0, -14, 31, 9, 6)),
                L(_s([(-20, -18), (-14, -25), (-7, -21)], False)), L(_s([(4, -6), (11, -12), (18, -8)], False)),
                L(_s([(-8, 2), (-2, -4), (4, -1)], False)), L(_s([(-4, -32), (2, -37), (9, -33)], False)),
                L(_s([(0, 20), (1, 40)], False), 0.8)]
    if v == 1:  # a fir in three tiers
        parts = [F(_p([(-5, 20), (5, 20), (5, 44), (-5, 44)]))]
        for top, base, wide in ((-14, 24, 34), (-30, 6, 26), (-48, -14, 18)):
            parts.append(F(_p([(0, top), (wide * 0.6, base - (base - top) * 0.35), (wide * 0.4, base - (base - top) * 0.3),
                               (wide, base), (wide * 0.35, base - 4), (0, base), (-wide * 0.35, base - 4),
                               (-wide, base), (-wide * 0.4, base - (base - top) * 0.3), (-wide * 0.6, base - (base - top) * 0.35)])))
        return parts
    # uprooted, the roots spread out below
    roots = _p([(-6, 14), (6, 14), (8, 28), (26, 42), (14, 39), (11, 47), (4, 35), (0, 48), (-4, 35), (-11, 47),
                (-14, 39), (-26, 42), (-8, 28)])
    return [F(roots), F(_lumps(0, -18, 28, 7, 7, -70)), L(_s([(-12, -24), (-4, -30), (4, -26)], False)),
            L(_s([(-2, -8), (6, -14), (14, -10)], False)), L(_s([(-18, -8), (-12, -4)], False))]


def _leaf_shape(length, wide):
    return [(0, 0), (wide * 0.9, -length * 0.25), (wide, -length * 0.6), (0, -length), (-wide, -length * 0.6), (-wide * 0.9, -length * 0.25)]


def leaf(v):
    if v == 0:  # an oak leaf, lobed
        half = [(0, -46), (8, -40), (7, -32), (15, -28), (13, -18), (22, -12), (17, -2), (24, 6), (17, 14), (19, 24), (11, 27), (7, 34), (2, 38)]
        veins = "".join(f"M0 {y}L{x} {y - 8}M0 {y}L{-x} {y - 8}" for x, y in ((10, -24), (15, -6), (14, 12), (8, 28)))
        return [F(_s(half + [(0, 36)] + _mir(half[-1:0:-1]))), L("M0 -40L0 50", 1.4), L(veins, 0.8)]
    if v == 1:  # a linden leaf, heart-shaped
        half = [(0, -46), (10, -32), (24, -10), (28, 10), (20, 26), (8, 28), (0, 22)]
        veins = "".join(f"M0 {y}L{x} {y - 10}M0 {y}L{-x} {y - 10}" for x, y in ((12, -20), (18, -4), (16, 12)))
        return [F(_sym(half)), L("M0 -38L0 22L5 46", 1.4), L(veins, 0.8)]
    # a sprig of three leaves
    parts = [B("M0 48L0 8M0 24L-14 10M0 24L14 10", 4)]
    for turn, (bx, by) in ((-48, (-14, 10)), (48, (14, 10)), (0, (0, 8))):
        shape = _move(_rot(_leaf_shape(40, 11), turn), bx, by)
        rib = _move(_rot([(0, -2), (0, -36)], turn), bx, by)
        parts += [F(_s(shape)), L(_p(rib, False), 0.8)]
    return parts


def flower(v):
    if v == 0:  # a rose: five petals, barbs between them, seeded
        barbs = "".join(_p([(math.cos(a - 0.13) * 22, math.sin(a - 0.13) * 22), (math.cos(a) * 44, math.sin(a) * 44),
                            (math.cos(a + 0.13) * 22, math.sin(a + 0.13) * 22)])
                        for a in (math.radians(-54 + 72 * i) for i in range(5)))
        petals = [(math.cos(t) * (31 + 9 * math.cos(5 * (t + math.pi / 2))), math.sin(t) * (31 + 9 * math.cos(5 * (t + math.pi / 2))))
                  for t in (math.tau * i / 60 for i in range(60))]
        inner = [(math.cos(t) * (17 + 4 * math.cos(5 * (t + math.pi / 2) + math.pi)), math.sin(t) * (17 + 4 * math.cos(5 * (t + math.pi / 2) + math.pi)))
                 for t in (math.tau * i / 60 for i in range(60))]
        seeds = "".join(_circle(math.cos(a) * 4.5, math.sin(a) * 4.5, 1.4) for a in (math.tau * i / 5 for i in range(5)))
        return [F(barbs), F(_s(petals)), L(_s(inner), 1.0), F(_circle(0, 0, 8)), D(seeds)]
    if v == 1:  # a fleur-de-lis
        middle = _sym([(0, -50), (8, -38), (12, -22), (10, -8), (5, 2), (0, 4)])
        side = [(5, 4), (9, -10), (20, -22), (34, -25), (44, -16), (42, -3), (35, -1), (36, -10), (30, -15), (21, -10), (15, 2), (13, 8)]
        lower = [(7, 16), (18, 18), (27, 28), (21, 33), (13, 25), (5, 19)]
        return [F(_s(side)), F(_s(_mir(side))), F(middle), F(_s(lower)), F(_s(_mir(lower))),
                F(_sym([(0, 14), (6, 20), (4, 30), (0, 36)])), F(_p([(-19, 4), (19, 4), (19, 15), (-19, 15)])),
                L("M-19 9.5L19 9.5", 0.8)]
    # a tulip on its stalk, with two leaves
    head = _s([(-17, -40), (-8, -28), (0, -46), (8, -28), (17, -40), (19, -20), (12, -7), (0, -3), (-12, -7), (-19, -20)])
    blade = [(1, 42), (13, 26), (26, 2), (16, 22), (2, 32)]
    return [F(_p([(-2, -6), (2, -6), (2.5, 48), (-2.5, 48)])), F(_s(blade)), F(_s(_mir(blade))), F(head),
            L(_s([(-8, -27), (-6, -14), (0, -6)], False)), L(_s([(8, -27), (6, -14), (0, -6)], False))]


def _ear(x, y, turn, length=30, wide=5.5):
    shape = _move(_rot(_leaf_shape(length, wide), turn), x, y)
    grains = _move(_rot([(-wide, -length * 0.3), (0, -length * 0.42), (wide, -length * 0.3), (-wide, -length * 0.55),
                         (0, -length * 0.67), (wide, -length * 0.55)], turn), x, y)
    awns = _move(_rot([(0, -length), (-6, -length - 12), (0, -length), (6, -length - 12)], turn), x, y)
    return [F(_s(shape)), L(_p(grains[:3], False) + _p(grains[3:], False), 0.8), L(_p(awns[:2], False) + _p(awns[2:], False), 0.8)]


def garb(v):
    if v == 0:  # a sheaf of wheat, banded
        parts = [F(_p([(-14, 48), (14, 48), (7, 20), (5, 4), (-5, 4), (-7, 20)])),
                 L("M-8 46L-3 8M0 46L0 8M8 46L3 8M-12 46L-5 22M12 46L5 22", 0.7)]
        for turn in (-50, -30, -12, 12, 30, 50, 0):
            parts += _ear(math.sin(math.radians(turn)) * 4, 6, turn, 30, 5)
        return parts + [F(_p([(-9, 16), (9, 16), (10, 23), (-10, 23)]))]
    if v == 1:  # three ears, their stalks crossed and tied
        parts = [B("M-14 46L10 -6M14 46L-10 -6M0 48L0 -10", 2.6)]
        for turn, x, y in ((-24, -12, -4), (24, 12, -4), (0, 0, -10)):
            parts += _ear(x, y, turn, 34, 6)
        return parts + [F(_p([(-8, 24), (8, 24), (8, 30), (-8, 30)])), F(_s([(2, 40), (16, 28), (26, 18), (12, 34)])),
                        F(_s([(-2, 40), (-16, 28), (-26, 18), (-12, 34)]))]
    # one tall ear with two leaves
    parts = [B("M0 48L0 -6", 3)]
    for i in range(6):
        y = -6 - i * 7
        for side in (-1, 1):
            grain = _move(_rot(_leaf_shape(12, 4), side * 30), side * 1.5, y)
            parts.append(F(_s(grain)))
    parts += [F(_sym([(0, -52), (3, -48), (0, -42)])), L("M0 -48L-4 -58M0 -48L4 -58", 0.7),
              F(_s([(1, 30), (16, 14), (26, -4), (14, 18), (2, 22)])), F(_s([(-1, 40), (-16, 24), (-26, 6), (-14, 28), (-2, 32)]))]
    return parts


def grapes(v):
    rows = {0: ((-18, 4), (-6, 3), (6, 2), (18, 1)), 1: ((-14, 4), (-2, 3), (10, 2), (22, 1)), 2: ((-16, 3), (-6, 4), (5, 3), (15, 2), (24, 1))}[v]
    r = 7 if v != 2 else 6.4
    parts = []
    if v == 0:
        parts += [B("M0 -20L0 -34Q2 -42 10 -44", 3), F(_s(_move(_rot(_leaf_shape(30, 12), 60), 2, -32)))]
    elif v == 1:
        parts += [B("M-30 -38Q0 -46 30 -36M0 -42L0 -20", 3), F(_s(_move(_rot(_leaf_shape(26, 11), -70), -6, -42))),
                  F(_s(_move(_rot(_leaf_shape(26, 11), 70), 8, -40))), L("M24 -38Q34 -30 28 -26Q24 -24 26 -30", 1)]
    else:
        parts += [B("M0 -24L0 -36", 3), F(_s(_move(_rot(_leaf_shape(28, 12), -55), -2, -34))), L("M2 -34Q14 -44 18 -36Q18 -30 12 -33", 1)]
    for y, count in rows:
        for i in range(count):
            x = (i - (count - 1) / 2) * r * 1.9
            parts += [F(_circle(x, y, r)), L(_s([(x - r * 0.5, y - r * 0.2), (x - r * 0.2, y - r * 0.55)], False), 0.7)]
    return parts


def fruit(v):
    if v == 0:  # an apple
        return [F(_sym([(0, -24), (10, -30), (26, -24), (32, -6), (28, 16), (16, 30), (6, 30), (0, 27)])),
                B("M0 -24Q-2 -34 -6 -40", 3), F(_s(_move(_rot(_leaf_shape(24, 9), 70), -2, -32))), L(_s([(-18, -12), (-22, 2)], False), 1)]
    if v == 1:  # a pear
        return [F(_sym([(0, -34), (7, -31), (10, -16), (20, 0), (28, 16), (24, 32), (10, 38), (0, 37)])),
                B("M0 -32Q1 -42 6 -46", 3), F(_s(_move(_rot(_leaf_shape(22, 8), -70), 2, -40))), L(_s([(-14, 6), (-18, 22)], False), 1)]
    # a pomegranate, crowned
    return [F(_sym([(0, -22), (14, -24), (28, -12), (31, 8), (21, 27), (0, 33)])),
            F(_p([(-8, -21), (-11, -36), (-4, -29), (0, -40), (4, -29), (11, -36), (8, -21)])),
            L(_s([(-18, -4), (-20, 12)], False), 1), L("M-8 -21L8 -21", 0.8)]


# --- Water ------------------------------------------------------------------------------------

_FISH = [(-46, 1), (-38, -9), (-18, -15), (6, -14), (26, -7), (34, 0), (26, 7), (6, 13), (-18, 14), (-38, 9)]


def _fish():
    return [F(_p([(-6, -14), (4, -25), (15, -12)])), F(_p([(-4, 12), (4, 21), (11, 11)])),
            F(_p([(30, 0), (48, -17), (43, 0), (48, 17)])), F(_s(_FISH)), D(_circle(-34, -2, 2.4)),
            L(_s([(-27, -10), (-24, 0), (-27, 10)], False), 1),
            L("M-12 -6Q-8 -2 -12 2M-4 -6Q0 -2 -4 2M4 -6Q8 -2 4 2M12 -5Q16 -2 12 1M-8 2Q-4 6 -8 10M0 2Q4 6 0 10", 0.7),
            L("M-46 2L-40 3", 0.9)]


def fish(v):
    if v == 0:
        return _fish()
    if v == 1:  # head up
        return moved(_fish(), turn=90)
    # two fish back to back, heads up
    return moved(_fish(), -14, 0, 0.92, 90, True) + moved(_fish(), 14, 0, 0.92, -90, False)


def escallop(v):
    ribs, half, reach = {0: (9, 42, 74), 1: (11, 48, 70), 2: (7, 38, 76)}[v]
    hinge = (0.0, -36.0)
    rim = []
    for i in range(ribs * 2 + 1):
        a = math.radians(90 + half * (1 - 2 * i / (ribs * 2)))
        r = reach if i % 2 == 0 else reach - 6
        rim.append((math.cos(a) * r, hinge[1] + math.sin(a) * r))
    body = _chain(("p", [(-6, -34)]), ("s", rim[::-1]), ("p", [(6, -34)]))
    ears = [(-6, -36), (-22, -42), (-24, -30), (-10, -26)]
    lines = "".join(_p([(0, -32), (x * 0.9, hinge[1] + (y - hinge[1]) * 0.9)], False) for x, y in rim[2:-1:2])
    return [F(_p(ears)), F(_p(_mir(ears))), F(body), L(lines, 0.9)]


def fountain(v):
    if v == 1:  # a basin with water rising from it
        return [F(_p([(-6, 22), (6, 22), (10, 40), (-10, 40)])), F(_p([(-22, 40), (22, 40), (22, 46), (-22, 46)])),
                B("M0 18L0 -30M0 -30Q-16 -44 -26 -10M0 -30Q16 -44 26 -10M0 -14Q-10 -20 -14 2M0 -14Q10 -20 14 2", 3.2),
                F(_s([(-36, 8), (36, 8), (28, 22), (-28, 22)])), L("M-30 12L30 12", 0.8)]
    # a roundel barry wavy of silver and blue
    r, bands = 40, (3 if v == 0 else 2)
    parts = [C("#f1efe8", _circle(0, 0, r))]
    for i in range(bands):
        y = -r + (i + 0.5) * 2 * r / bands + 2
        half = math.sqrt(max(0.0, r * r - y * y)) - 4
        line = [(x, y + 4 * math.sin(x / 6)) for x in (i2 * half / 10 - half for i2 in range(21))]
        parts.append(("s#2a5aa7", _s(line, False), 9 if bands == 3 else 13))
    return parts + [L(_circle(0, 0, r), 1.4)]


def ship(v):
    if v == 0:  # a cog: one mast, a square sail, castles fore and aft
        hull = _s([(-46, 2), (-30, 6), (30, 6), (46, 2), (38, 22), (20, 30), (-20, 30), (-38, 22)])
        return [F(_p([(-2, 6), (2, 6), (2, -46), (-2, -46)])), F(_p([(2, -46), (18, -42), (2, -38)])),
                F(_s([(-22, -38), (22, -38), (26, -14), (22, -4), (-22, -4), (-26, -14)])), L("M0 -36L0 -6M-24 -22Q0 -18 24 -22", 0.8),
                F(hull), F(_p([(-44, 2), (-26, 2), (-26, -8), (-44, -8)])), F(_p([(26, 2), (44, 2), (44, -8), (26, -8)])),
                L("M-38 14L38 14M-30 22L30 22", 0.8)]
    if v == 1:  # a galley with oars and a lateen sail
        hull = _s([(-50, -2), (-36, 6), (36, 6), (50, -6), (40, 16), (-38, 16)])
        oars = "".join(f"M{x} 10L{x - 8} 34" for x in range(-28, 34, 10))
        return [B(oars, 2.4), F(_p([(-2, 6), (2, 6), (2, -40), (-2, -40)])),
                F(_s([(-30, -2), (0, -40), (28, -44), (14, -24), (-6, -4)])), F(hull), L("M-40 10L42 10", 0.8)]
    # an anchor
    return [F(_p([(-3, -32), (3, -32), (3, 30), (-3, 30)])), F(_p([(-20, -30), (20, -30), (20, -24), (-20, -24)])),
            F(_circle(0, -40, 8)), U(_circle(0, -40, 4)),
            F(_chain(("s", [(-34, 14), (-28, 28), (-14, 38), (0, 42), (14, 38), (28, 28), (34, 14)]), ("p", [(40, 10), (36, 24)]),
                     ("s", [(30, 34), (14, 44), (0, 48), (-14, 44), (-30, 34)]), ("p", [(-36, 24), (-40, 10)]))),
            F(_p([(-34, 14), (-42, 4), (-28, 10)])), F(_p([(34, 14), (42, 4), (28, 10)]))]


# --- Earth, stone and work --------------------------------------------------------------------

def mount(v):
    if v == 0:  # three rounded hills
        return [F(_chain(("s", [(-48, 40), (-48, 22), (-38, 6), (-26, 10), (-16, -14), (0, -26), (16, -14), (26, 10), (38, 6), (48, 22), (48, 40)]))),
                L(_s([(-26, 10), (-20, 24), (-18, 40)], False), 0.9), L(_s([(26, 10), (20, 24), (18, 40)], False), 0.9)]
    if v == 1:  # three peaks, snow on them
        return [F(_p([(-48, 40), (-30, 0), (-22, 8), (0, -38), (16, -8), (26, -16), (48, 40)])),
                L("M-38 18L-30 0L-26 10M-10 -18L0 -38L10 -18L5 -22L0 -14L-5 -22Z", 1), L("M20 0L26 -16L32 0", 1)]
    # one peak with rocky faces
    return [F(_p([(-48, 40), (-14, -22), (-4, -30), (6, -44), (14, -30), (24, -18), (48, 40)])),
            L("M6 -44L2 -10L-10 16M2 -10L16 8L12 40M-14 -22L-6 -6", 1)]


def _crenels(x0, x1, top, merlons, depth):
    """Points along the top of a wall from x0 to x1: merlons with gaps."""
    step = (x1 - x0) / (merlons * 2 - 1)
    out = []
    for i in range(merlons * 2 - 1):
        y = top if i % 2 == 0 else top + depth
        out += [(x0 + i * step, y), (x0 + (i + 1) * step, y)]
    return out


def _door(x, y, wide, high):
    r = wide / 2
    return f"M{f_(x - r)} {f_(y)}L{f_(x - r)} {f_(y - high + r)}A{f_(r)} {f_(r)} 0 0 1 {f_(x + r)} {f_(y - high + r)}L{f_(x + r)} {f_(y)}Z"


def tower(v):
    if v == 0:  # one tower, crenellated, with a door and windows
        top = _crenels(-24, 24, -46, 3, 9)
        return [F(_p([(-18, -24), (18, -24), (20, 44), (-20, 44)])),
                F(_p([(-24, -24)] + top + [(24, -24), (18, -18), (-18, -18)])),
                D(_door(0, 44, 15, 26)), D(_door(-8, -2, 5, 11)), D(_door(8, -2, 5, 11)),
                L("M-19 8L19 8M-20 26L-8 26M8 26L20 26M-18 -12L18 -12", 0.7)]
    if v == 1:  # a castle: two towers and a gate between them
        wall = _crenels(-24, 24, -6, 4, 7)
        parts = [F(_p([(-24, 44), (-24, -6)] + wall + [(24, -6), (24, 44)]))]
        for x in (-34, 34):
            parts += [F(_p([(x - 11, 44), (x - 11, -24)] + _crenels(x - 13, x + 13, -38, 3, 7)[0:1] +
                           [(x - 13, -38)] + _crenels(x - 13, x + 13, -38, 3, 7) + [(x + 13, -38), (x + 11, -24), (x + 11, 44)])),
                      D(_door(x, -10, 5, 10)), L(f"M{x - 11} 10L{x + 11} 10M{x - 11} 26L{x + 11} 26", 0.7)]
        return parts + [D(_door(0, 44, 22, 30)), L("M-6 44L-6 22M0 44L0 18M6 44L6 22M-10 30L10 30", 0.9)]
    # three towers, the middle one taller
    parts = []
    for x, top, half in ((-28, -20, 12), (28, -20, 12), (0, -46, 15)):
        parts += [F(_p([(x - half, 44)] + _crenels(x - half - 2, x + half + 2, top, 3, 7) + [(x + half, 44)])),
                  D(_door(x, top + 26, 5, 10))]
    return parts + [D(_door(0, 44, 14, 22)), L("M-40 16L-16 16M16 16L40 16M-15 0L15 0", 0.7)]


def _hammer(k=1.0):
    return [F(_p([(-2.5, -30), (2.5, -30), (3.2, 48), (-3.2, 48)])), F(_p([(-15, -44), (15, -44), (14, -29), (-14, -29)])),
            L("M-9 -44L-9 -29M9 -44L9 -29", 0.7)]


def _pick():
    return [F(_p([(-2.5, -36), (2.5, -36), (3.2, 48), (-3.2, 48)])), F(_s([(-34, -30), (-14, -40), (0, -43), (14, -40), (34, -30), (14, -35), (0, -36), (-14, -35)])),
            F(_p([(-5, -44), (5, -44), (5, -32), (-5, -32)]))]


def tools(v):
    if v == 0:  # a pick and a hammer, crossed
        return moved(_pick(), 0, 2, 0.95, 38) + moved(_hammer(), 0, 2, 0.95, -38)
    if v == 1:  # an anvil
        return [F(_chain(("s", [(-48, -18), (-36, -16), (-22, -22)]), ("p", [(30, -22), (30, -8), (14, -4), (10, 8), (22, 22), (22, 30), (-22, 30),
                                                                          (-22, 22), (-10, 8), (-14, -4), (-26, -8)]),
                         ("s", [(-26, -8), (-36, -11), (-48, -18)]))), L("M-20 -16L28 -16", 0.8), L("M-14 22L14 22", 0.8)]
    # two hammers, crossed
    return moved(_hammer(), 0, 2, 0.95, 38) + moved(_hammer(), 0, 2, 0.95, -38)


def gem(v):
    if v == 0:  # a cut gem from the side
        return [F(_p([(-36, -12), (-20, -30), (20, -30), (36, -12), (0, 38)])),
                L("M-36 -12L36 -12M-20 -30L-12 -12L0 -30L12 -12L20 -30M-12 -12L0 38L12 -12M-36 -12L0 38M36 -12L0 38", 0.9)]
    if v == 1:  # a lozenge, faceted
        return [F(_p([(0, -46), (30, 0), (0, 46), (-30, 0)])),
                L("M0 -26L16 0L0 26L-16 0ZM0 -46L0 -26M30 0L16 0M0 46L0 26M-30 0L-16 0", 0.9)]
    # a round gem from above
    out = [(math.cos(math.radians(22.5 + 45 * i)) * 38, math.sin(math.radians(22.5 + 45 * i)) * 38) for i in range(8)]
    inner = [(x * 0.5, y * 0.5) for x, y in out]
    return [F(_p(out)), L(_p(inner) + "".join(_p([a, b], False) for a, b in zip(out, inner)), 0.9)]


def roundel(v):
    if v == 0:  # a coin
        return [F(_circle(0, 0, 36)), L(_circle(0, 0, 29), 1), L("M-14 -18Q-20 -10 -20 0", 1.2)]
    if v == 1:  # a coin stamped with a star
        return [F(_circle(0, 0, 36)), L(_circle(0, 0, 29), 1), L(_star(0, 0, 6, 18, 8), 1.2)]
    # a purse of money, tied
    return [F(_sym([(0, -24), (6, -26), (12, -36), (19, -30), (12, -21), (26, -6), (32, 14), (26, 32), (12, 38), (0, 38)])),
            L("M-13 -20Q0 -15 13 -20", 1.3), L("M-14 -20Q-24 -26 -20 -36", 1.3), L("M-10 6Q0 12 10 6", 0.8)]


def flame(v):
    if v == 0:  # a flame of three tongues
        p = lambda a, b: f"{f_(a * 30)} {f_(42 - b * 66)}"  # noqa: E731
        d = (f"M{p(-1, 0)}Q{p(-1.3, 0.5)} {p(-0.8, 0.85)}Q{p(-0.7, 0.55)} {p(-0.45, 0.65)}Q{p(-0.6, 1.05)} {p(-0.1, 1.3)}"
             f"Q{p(-0.05, 0.85)} {p(0.12, 0.9)}Q{p(0.3, 1.15)} {p(0.55, 1.1)}Q{p(0.45, 0.8)} {p(0.7, 0.7)}"
             f"Q{p(0.95, 0.85)} {p(1, 0.95)}Q{p(1.3, 0.45)} {p(1, 0)}Z")
        return [F(d), L(_s([(-8, 36), (-12, 18), (-4, 4)], False), 0.9), L(_s([(10, 34), (12, 20), (8, 12)], False), 0.9)]
    tongues = F(_s([(-22, 2), (-26, -16), (-14, -28), (-12, -14), (-4, -40), (4, -22), (12, -34), (14, -18), (24, -24), (24, -6), (20, 2)]))
    if v == 1:  # a brazier, burning
        return [tongues, F(_s([(-30, 0), (30, 0), (24, 16), (0, 20), (-24, 16)])), L("M-26 6L26 6", 0.8),
                B("M-14 18L-22 44M14 18L22 44M0 20L0 44", 3.4)]
    # a torch
    return [F(_p([(-5, 2), (5, 2), (3, 48), (-3, 48)])), F(_p([(-8, -6), (8, -6), (6, 6), (-6, 6)])), L("M-5 18L5 18M-4 30L4 30", 0.9),
            F(_s([(-12, -6), (-14, -22), (-6, -32), (-4, -22), (2, -46), (6, -26), (12, -30), (12, -14), (10, -6)]))]


def cup(v):
    if v == 0:  # a covered cup
        return [F(_p([(-16, 44), (16, 44), (8, 38), (3, 20), (-3, 20), (-8, 38)])),
                F(_s([(-22, -14), (22, -14), (20, 4), (8, 18), (0, 21), (-8, 18), (-20, 4)])),
                F(_s([(-24, -14), (-18, -26), (0, -32), (18, -26), (24, -14)])), F(_circle(0, -37, 5)),
                L("M-21 -6L21 -6", 0.8), F(_circle(0, 30, 4))]
    if v == 1:  # a chalice
        return [F(_p([(-20, 44), (20, 44), (8, 38), (3, 8), (-3, 8), (-8, 38)])), F(_circle(0, 18, 6)),
                F(_sym([(0, -38), (28, -38), (24, -16), (12, 2), (0, 8)])), L("M-26 -28L26 -28", 0.8)]
    # a jug with a handle
    return [B("M14 -26Q36 -22 30 2Q26 14 18 18", 5), F(_sym([(0, -28), (12, -28), (10, -18), (24, 0), (26, 18), (16, 36), (12, 44), (0, 44)])),
            F(_p([(-12, -28), (-22, -36), (-8, -36)])), L("M-22 8L22 8M-22 14L22 14", 0.8)]


def sun(v):
    if v == 0:  # in splendour: straight and wavy rays
        wavy = "".join(_s(_rot([(0, -24), (5, -32), (-3, -40), (2, -48)], a), False) for a in range(0, 360, 30))
        return [F(_star(0, 0, 12, 48, 24, -75)), B(wavy, 4), F(_circle(0, 0, 24)), L(_circle(0, 0, 18), 0.8)]
    if v == 1:  # straight rays round a ringed disc
        return [F(_star(0, 0, 16, 48, 28)), F(_circle(0, 0, 26)), L(_circle(0, 0, 18) + _circle(0, 0, 10), 0.9)]
    # rising
    rays = "".join(_p([_rot([(-5, 12)], a)[0], _rot([(0, -14)], a)[0], _rot([(5, 12)], a)[0]]) for a in ())
    points = []
    for i in range(11):
        a = math.radians(180 + i * 18)
        r = 46 if i % 2 == 0 else 36
        if 0 < i < 10:
            points += [(math.cos(a - 0.12) * 26, 22 + math.sin(a - 0.12) * 26), (math.cos(a) * r, 22 + math.sin(a) * r),
                       (math.cos(a + 0.12) * 26, 22 + math.sin(a + 0.12) * 26)]
    del rays
    disc = _p(_ring(0, 22, 28, 30, 180, 360))
    return [F(_p(points)), F(disc), L("M-40 22L40 22M-28 30L28 30M-20 38L20 38", 1.2)]


def wheel(v):
    spokes, rim, width = {0: (8, 8, 4), 1: (6, 9, 6), 2: (12, 6, 2.6)}[v]
    lines = "".join(f"M0 0L{f_(math.cos(math.tau * i / spokes) * 36)} {f_(math.sin(math.tau * i / spokes) * 36)}" for i in range(spokes))
    parts = [F(_circle(0, 0, 44)), U(_circle(0, 0, 44 - rim)), B(lines, width), F(_circle(0, 0, 9)), D(_circle(0, 0, 3))]
    if v == 2:
        parts.insert(2, L(_circle(0, 0, 40), 0.8))
    return parts


# --- People's things --------------------------------------------------------------------------

def _key(bit=1):
    bow = _s([(0, -50), (10, -46), (13, -36), (10, -26), (0, -22), (-10, -26), (-13, -36), (-10, -46)])
    ward = [(3, 24), (3 + 15 * bit, 24), (3 + 15 * bit, 30), (3 + 9 * bit, 30), (3 + 9 * bit, 36), (3 + 15 * bit, 36), (3 + 15 * bit, 42), (3, 42)]
    return [F(_p([(-3, -24), (3, -24), (3, 44), (-3, 44)])), F(_p(ward)), F(bow), U(_circle(0, -36, 6)),
            F(_p([(-6, -24), (6, -24), (6, -19), (-6, -19)]))]


def key(v):
    if v == 0:
        return _key()
    if v == 1:  # two keys crossed, their wards outwards
        return moved(_key(-1), 0, 0, 0.95, 36) + moved(_key(1), 0, 0, 0.95, -36)
    return moved(_key(-1), -13, 0, 0.92) + moved(_key(1), 13, 0, 0.92)


def _sword():
    return [F(_p([(0, -50), (5, -40), (5, 18), (-5, 18), (-5, -40)])), L("M0 -40L0 14", 0.8),
            F(_s([(-22, 18), (-16, 16), (16, 16), (22, 18), (16, 24), (-16, 24)])), F(_p([(-3, 24), (3, 24), (3, 38), (-3, 38)])),
            F(_circle(0, 43, 5))]


def sword(v):
    if v == 0:
        return _sword()
    if v == 1:  # two swords crossed, points up
        return moved(_sword(), 0, 0, 0.95, 36) + moved(_sword(), 0, 0, 0.95, -36)
    # a battle-axe
    return [F(_p([(-3, -40), (3, -40), (3.5, 48), (-3.5, 48)])), F(_p([(0, -50), (4, -40), (-4, -40)])),
            F(_s([(-3, -34), (-18, -44), (-30, -30), (-32, -10), (-24, 4), (-3, -8)])), F(_p([(3, -30), (18, -22), (3, -16)])),
            L("M-26 -30Q-28 -16 -22 -4", 0.8)]


def book(v):
    if v == 1:  # a closed book with clasps
        return [F(_p([(-28, -40), (30, -40), (30, 40), (-28, 40)])), L("M-21 -40L-21 40", 1.2),
                F(_p([(26, -24), (36, -24), (36, -16), (26, -16)])), F(_p([(26, 16), (36, 16), (36, 24), (26, 24)])),
                F(_circle(4, 0, 9)), L(_circle(4, 0, 5), 0.8),
                F(_p([(-21, -40), (-12, -40), (-21, -31)])), F(_p([(30, -40), (21, -40), (30, -31)])),
                F(_p([(-21, 40), (-12, 40), (-21, 31)])), F(_p([(30, 40), (21, 40), (30, 31)]))]
    cover = _chain(("s", [(0, -26), (-22, -32), (-48, -28)]), ("p", [(-48, 28)]), ("s", [(-48, 28), (-22, 24), (0, 32), (22, 24), (48, 28)]),
                   ("p", [(48, -28)]), ("s", [(48, -28), (22, -32), (0, -26)]))
    left = _chain(("s", [(0, -22), (-20, -28), (-44, -24)]), ("p", [(-44, 22)]), ("s", [(-44, 22), (-20, 18), (0, 26)]))
    lines = "".join(f"M{x0} {y}Q-20 {y - 4} -6 {y + 1}M{-x0} {y}Q20 {y - 4} 6 {y + 1}" for x0, y in ((-38, -12), (-38, -4), (-38, 4), (-38, 12)))
    parts = [F(cover), F(left), F(transform(left, flip=True)), L(lines, 0.7), L("M0 -22L0 26", 1)]
    if v == 2:  # with a ribbon hanging from it
        parts += [C("#c22a2a", _p([(8, 22), (14, 22), (14, 44), (11, 40), (8, 44)]))]
    return parts


def crown(v):
    band = [F(_p([(-36, 10), (36, 10), (36, 26), (-36, 26)])), D(_circle(-20, 18, 3) + _circle(0, 18, 3.4) + _circle(20, 18, 3))]
    if v == 0:  # three leaves on a jewelled band
        leaves = []
        for x in (-26, 0, 26):
            leaves.append(F(_s([(x, -24), (x + 7, -16), (x + 11, -6), (x + 5, 0), (x + 8, 10), (x - 8, 10), (x - 5, 0), (x - 11, -6), (x - 7, -16)])))
        return leaves + [F(_circle(-13, 2, 3.5)), F(_circle(13, 2, 3.5))] + band
    if v == 1:  # arched, an orb on top
        return [B("M-34 10Q-30 -30 0 -30Q30 -30 34 10M-14 10Q-12 -26 0 -30Q12 -26 14 10", 4), F(_circle(0, -36, 6)),
                F(_p([(-1.5, -50), (1.5, -50), (1.5, -42), (-1.5, -42)])), F(_p([(-5, -47), (5, -47), (5, -45), (-5, -45)]))] + band
    # five points
    return [F(_p([(-36, 10), (-36, -10), (-24, 4), (-14, -22), (-6, 2), (0, -30), (6, 2), (14, -22), (24, 4), (36, -10), (36, 10)]))] + band


# --- Beasts and birds -------------------------------------------------------------------------

def bull(v):
    head = _sym([(0, -20), (14, -21), (20, -12), (20, 2), (16, 18), (13, 30), (15, 40), (9, 46), (0, 47)])
    if v == 2:  # a longhorn ox
        horn = [(13, -16), (28, -18), (44, -26), (52, -38), (50, -24), (34, -10), (18, -7)]
    else:
        horn = [(13, -16), (26, -22), (35, -33), (36, -48), (42, -35), (36, -19), (24, -9), (18, -8)]
    ear = [(19, -6), (32, -7), (41, 0), (32, 4), (19, 4)]
    parts = [F(_s(horn)), F(_s(_mir(horn))), F(_s(ear)), F(_s(_mir(ear))), F(head),
             D(_circle(-10, -2, 2.6) + _circle(10, -2, 2.6) + _circle(-5, 40, 2.4) + _circle(5, 40, 2.4)),
             L("M-6 -14Q0 -9 6 -14M-8 -8Q0 -3 8 -8", 0.8), L("M-12 32Q0 28 12 32", 0.8)]
    if v == 1:  # a ring through the nose
        parts.append(("s#e9b82f", _circle(0, 48, 6), 2.6))
    return parts


def ram(v):
    if v == 2:  # a goat: horns swept back, a beard
        head = _sym([(0, -22), (9, -22), (13, -12), (12, 6), (8, 24), (6, 36), (0, 40)])
        horn = [(4, -20), (10, -40), (22, -52), (17, -38), (12, -20)]
        ear = [(12, -8), (30, -4), (14, -2)]
        return [F(_s(horn)), F(_s(_mir(horn))), F(_p(ear)), F(_p(_mir(ear))), F(_p([(-5, 36), (5, 36), (2, 54), (0, 50), (-2, 54)])),
                F(head), D(_circle(-7, -4, 2.3) + _circle(7, -4, 2.3) + _circle(-3, 34, 1.8) + _circle(3, 34, 1.8)),
                L("M-12 -36L-8 -34M-16 -44L-12 -42M12 -36L8 -34M16 -44L12 -42", 0.8)]
    head = _sym([(0, -24), (10, -24), (14, -14), (14, 4), (10, 22), (7, 36), (0, 40)])
    outer = [(26 + (22 - 12 * t) * math.cos(a), -6 + (22 - 12 * t) * math.sin(a))
             for t, a in ((i / 20, math.radians(200 + i / 20 * 330)) for i in range(21))]
    inner = [(26 + (13 - 9 * t) * math.cos(a), -6 + (13 - 9 * t) * math.sin(a))
             for t, a in ((i / 20, math.radians(200 + i / 20 * 330)) for i in range(21))]
    ribs = "".join(_p([o, n], False) for o, n in list(zip(outer, inner))[2:19:2])
    horn = _s(outer + inner[::-1])
    parts = [F(horn), F(transform(horn, flip=True)), L(ribs + transform(ribs, flip=True), 0.7),
             F(_p([(12, 2), (24, 12), (14, 12)])), F(_p([(-12, 2), (-24, 12), (-14, 12)])), F(head),
             D(_circle(-8, -2, 2.3) + _circle(8, -2, 2.3) + _circle(-3, 35, 1.9) + _circle(3, 35, 1.9))]
    if v == 1:  # a curly forelock
        parts.append(L("M-6 -18Q-3 -22 0 -18Q3 -22 6 -18M-8 -12Q-4 -16 0 -12Q4 -16 8 -12", 1))
    return parts


def boar(v):
    neck = [(36, -16), (32, -2), (38, 8), (32, 16), (38, 26)] if v else [(36, -16), (36, 26)]
    outline = _chain(("s", [(-46, -4), (-36, -10), (-18, -18), (-2, -26), (12, -30), (26, -27), (36, -16)]), ("p", neck[1:]),
                     ("s", [(38, 26), (20, 24), (4, 20), (-18, 15), (-34, 11), (-44, 8), (-48, 2)]))
    bristles = _p([(-4, -25), (0, -34), (6, -28), (10, -37), (16, -30), (22, -36), (26, -27)])
    parts = [F(bristles), F(outline), F(_s([(2, -24), (10, -46), (18, -26)])),
             W(_s([(-34, 6), (-42, -10), (-30, 2)])), D(_circle(-14, -10, 2.6)),
             L("M-48 2L-26 4", 1), L("M-44 -6Q-42 0 -44 4", 0.8)]
    if v == 2:
        parts = moved(parts, 0, 0, 1, -12)
    return parts


def horse(v):
    if v == 2:  # a horseshoe
        outer = _ring(0, -4, 36, 30, 125, 415)
        inner = _ring(0, -4, 22, 30, 125, 415)
        holes = "".join(_circle(math.cos(math.radians(a)) * 29, -4 + math.sin(math.radians(a)) * 29, 2.2) for a in (160, 200, 240, 300, 340, 20))
        return [F(_p(outer + inner[::-1])), U(holes)]
    outline = _chain(("s", [(-44, 12), (-40, -2), (-28, -20), (-14, -34), (-4, -40)]),
                     ("p", [(-2, -52), (6, -38)]),
                     ("s", [(6, -38), (14, -32), (26, -14), (34, 10), (38, 40)]), ("p", [(4, 40)]),
                     ("s", [(4, 40), (-2, 24), (-12, 16), (-24, 22), (-36, 24), (-46, 20)]))
    mane = _p([(6, -38), (12, -42), (14, -30), (24, -30), (22, -16), (32, -14), (30, 0), (38, 2), (34, 14), (40, 18), (36, 28)])
    parts = [F(mane), F(outline), D(_circle(-16, -18, 2.6)), D(_circle(-40, 10, 2)), L("M-46 18L-36 19", 1)]
    if v == 1:  # bridled
        parts.append(("s#c22a2a", "M-42 4L-10 -28M-40 18L-26 4L-8 -4L-10 -28M-26 4L-30 -6", 2.6))
    return parts


def _antler(points, tines):
    beam = "M" + "L".join(f"{x} {y}" for x, y in points)
    return beam + "".join(f"M{a[0]} {a[1]}L{b[0]} {b[1]}" for a, b in tines)


def stag(v):
    if v == 2:  # a hunting horn on its strap
        return [B("M-26 -6Q-24 -40 0 -40Q24 -40 26 -10", 2.6),
                F(_chain(("s", [(-40, -10), (-30, 12), (-6, 24), (20, 18), (34, 2)]), ("p", [(44, -6), (40, 18)]),
                         ("s", [(32, 14), (18, 28), (-8, 32), (-32, 18), (-44, -6)]))),
                F(_p([(-46, -14), (-38, -14), (-38, -6), (-46, -6)])), L("M-14 22L-16 30M10 22L12 28", 2)]
    right = _antler([(6, -16), (14, -28), (22, -40), (26, -50)], [((12, -25), (24, -26)), ((18, -34), (30, -38)), ((22, -42), (34, -48))])
    if v == 1:  # the antlers alone, on the frontlet
        right = _antler([(6, -10), (16, -24), (26, -36), (30, -50)],
                        [((14, -21), (28, -18)), ((20, -30), (34, -32)), ((26, -38), (40, -44)), ((28, -44), (24, -54))])
        antlers = right + transform(right, flip=True)
        return [B(antlers, 5), F(_s([(-12, -12), (0, -16), (12, -12), (10, -2), (0, 2), (-10, -2)]))]
    antlers = right + transform(right, flip=True)
    head = _sym([(0, -16), (10, -16), (14, -8), (12, 8), (8, 24), (6, 36), (0, 38)])
    ear = [(12, -10), (27, -14), (34, -8), (25, -3), (14, -4)]
    return [B(antlers, 5), F(_s(ear)), F(_s(_mir(ear))), F(head),
            D(_circle(-7, -2, 2.3) + _circle(7, -2, 2.3) + _circle(-3, 34, 1.8) + _circle(3, 34, 1.8))]


def _wing(inverted=False):
    if inverted:
        return [(8, -12), (20, -18), (34, -16), (46, -6), (50, 6), (44, 8), (46, 20), (38, 18), (38, 32), (30, 26), (26, 38), (20, 26), (12, 30), (10, 8)]
    return [(8, -12), (18, -26), (30, -36), (44, -42), (50, -38), (48, -28), (40, -26), (46, -14), (38, -14), (42, -2), (32, -4), (34, 8), (24, 4), (24, 14), (12, 6)]


def eagle(v):
    wing = _wing(v == 2)
    feathers = "".join(_p([a, (12 + (a[0] - 12) * 0.35, -6 + (a[1] + 6) * 0.35)], False) for a in wing[5:-1:2])
    legs = "M6 18L16 30M16 30L22 30M16 30L18 36M16 30L12 36"
    tail = [(-4, 22), (-14, 44), (-6, 40), (0, 48), (6, 40), (14, 44), (4, 22)]
    head = [(-2, -16), (-6, -28), (-12, -34), (-20, -34), (-27, -29), (-22, -27), (-20, -24), (-14, -24), (-8, -18)]
    parts = [F(_p(wing)), F(_p(_mir(wing))), L(feathers + transform(feathers, flip=True), 0.8),
             B(legs + transform(legs, flip=True), 3), F(_p(tail)), F(_sym([(0, -20), (9, -16), (11, 0), (8, 16), (4, 26), (0, 28)]))]
    if v == 1:  # two heads
        parts += [F(_s(head)), F(_s(_mir(head))), D(_circle(-15, -30, 1.8) + _circle(15, -30, 1.8))]
    else:
        parts += [F(_s(head)), D(_circle(-15, -30, 1.8))]
    return parts + [L("M-8 -6Q0 -2 8 -6M-8 4Q0 8 8 4", 0.7)]


def martlet(v):
    body = _s([(-40, -4), (-33, -9), (-26, -14), (-16, -16), (-4, -12), (16, -4), (36, -2), (50, -10), (42, 3), (50, 14),
               (30, 8), (10, 12), (-10, 12), (-22, 8), (-32, 2)])
    if v == 2:  # flying, the wings up
        return [F(_s([(-8, -12), (-14, -36), (-4, -48), (6, -30), (8, -10)])), F(body), F(_s([(2, -12), (14, -40), (28, -46), (22, -24), (12, -6)])),
                D(_circle(-30, -8, 1.8)), L("M-40 -4L-46 -2L-40 0", 1)]
    parts = [F(body), F(_s([(-10, -10), (12, -22), (32, -18), (24, -10), (6, 0)])), D(_circle(-30, -8, 1.8)),
             F(_p([(-4, 12), (-8, 22), (-2, 18), (0, 24), (2, 12)])), L("M-40 -4L-47 -2L-40 0", 1), L("M2 -10L18 -14M6 -5L22 -10", 0.7)]
    if v == 1:  # with a sprig in its beak
        parts += [B("M-44 -2Q-50 6 -46 16", 1.6), F(_s(_move(_rot(_leaf_shape(12, 4), -120), -48, 4))),
                  F(_s(_move(_rot(_leaf_shape(12, 4), -200), -46, 12)))]
    return parts


def bee(v):
    if v == 1:  # a skep (hive)
        return [F(_sym([(0, -36), (14, -32), (26, -20), (32, -2), (36, 18), (36, 32), (0, 32)])),
                L("M-20 -24Q0 -18 20 -24M-29 -10Q0 -2 29 -10M-34 6Q0 14 34 6M-36 20Q0 28 36 20", 1), D(_door(0, 32, 12, 12)),
                F(_p([(-40, 32), (40, 32), (40, 38), (-40, 38)]))]
    if v == 2:
        upper = _s([(6, -14), (22, -30), (38, -26), (36, -12), (12, -8)])
        lower = _s([(8, -6), (26, -4), (32, 8), (18, 8)])
    else:
        upper = _s([(6, -14), (26, -30), (42, -24), (34, -10), (10, -8)])
        lower = _s([(8, -6), (30, -2), (32, 10), (16, 6)])
    return [F(upper), F(transform(upper, flip=True)), F(lower), F(transform(lower, flip=True)),
            L("M-4 -32Q-8 -42 -14 -44M4 -32Q8 -42 14 -44", 1), F(_circle(0, -28, 6)), F(_circle(0, -16, 8)),
            F(_sym([(0, -8), (10, -4), (12, 12), (8, 28), (0, 38)])), L("M-11 4L11 4M-12 14L12 14M-10 24L10 24", 2.2)]


# --- For companies: wolves, lions, bears, spears ----------------------------------------------

def wolf(v):
    """A wolf's head cut off at the neck, facing left; a hound's with a
    collar; a wolf's with open jaws."""
    if v == 2:  # jaws open, tongue out
        snout = [(-48, -6), (-30, -12)]
        jaw = [(-14, 14), (-30, 14), (-46, 18), (-40, 8), (-30, 4)]
    else:
        snout = [(-48, -2), (-46, -8), (-30, -12)]
        jaw = [(-14, 14), (-30, 10), (-44, 7), (-48, 3)]
    ears = [(-16, -18), (-10, -28), (-4, -50), (4, -32), (10, -34), (18, -50), (20, -26)]
    if v == 1:  # a hound: no pricked ears, a long drooping one
        ears = [(-16, -18), (-4, -24), (14, -24)]
    outline = _chain(("s", snout + [(-16, -18)]), ("p", ears[1:]), ("s", [ears[-1], (30, -10), (34, 8)]), ("p", [(38, 32), (6, 32)]),
                     ("s", [(6, 32), (0, 20)] + jaw))
    parts = [F(outline), D(_circle(-18, -8, 2.6)), D(_circle(-46, -4, 2.2) if v != 2 else _circle(-46, -8, 2.2)),
             L("M30 -4Q24 8 28 20M22 0Q18 10 22 22", 0.8)]
    if v == 0:
        parts += [L("M-48 3L-28 4", 1), W(_p([(-42, 4), (-40, 9), (-37, 4)])), L("M-2 -42L2 -32M14 -42L14 -32", 0.7)]
    if v == 1:
        parts += [F(_s([(4, -22), (18, -22), (22, -4), (18, 14), (10, 16), (6, 0)])), L("M-48 3L-30 4", 1),
                  ("s#c22a2a", "M8 28L36 24", 6), ("s#e9b82f", _circle(22, 31, 3), 1.6)]
    if v == 2:
        parts += [D(_p([(-48, -6), (-30, 2), (-46, 18), (-40, 8), (-30, 4)])), ("#c4384a", _s([(-40, 6), (-50, 14), (-52, 22), (-44, 16), (-34, 8)]), 0),
                  W(_p([(-44, -4), (-42, 2), (-40, -3)])), W(_p([(-42, 14), (-40, 9), (-38, 13)]))]
    return parts


def lion(v):
    """A lion's face with its mane; its head in profile; its face with the
    tongue out."""
    if v == 1:
        mane = _p([(-6, -40), (4, -50), (10, -38), (22, -46), (24, -32), (38, -34), (34, -18), (46, -12), (36, -2), (46, 8), (34, 14),
                   (44, 26), (30, 28), (36, 42), (20, 36), (14, 48), (4, 34), (-6, 40), (-10, 24)])
        head = _chain(("s", [(-46, -8), (-38, -20), (-22, -28), (-6, -34)]), ("p", [(-6, -40), (6, -26)]),
                      ("s", [(6, -26), (12, -6), (8, 12), (-10, 24)]), ("s", [(-10, 24), (-24, 18), (-36, 14), (-46, 8), (-48, 0)]))
        return [F(mane), F(head), D(_circle(-20, -16, 2.6)), D(_circle(-44, -6, 2.4)), L("M-48 2L-30 4", 1),
                ("#c4384a", _s([(-44, 4), (-52, 8), (-54, 14), (-46, 12), (-38, 6)]), 0), L("M-4 -28Q2 -10 -4 10", 0.8)]
    mane = _lumps(0, 2, 42, 14, 7)
    face = _sym([(0, -26), (14, -26), (22, -14), (22, 6), (16, 22), (8, 32), (0, 34)])
    ears = _s([(14, -26), (22, -36), (28, -26), (22, -20)])
    parts = [F(mane), L(_ring_path(0, 2, 30), 0.8), F(ears), F(transform(ears, flip=True)), F(face),
             D(_circle(-9, -8, 2.6) + _circle(9, -8, 2.6)), D(_p([(-6, 8), (6, 8), (0, 14)])),
             L("M0 14L0 20M-10 22Q0 28 10 22", 1), L("M-16 -2L-10 -4M16 -2L10 -4", 0.7)]
    if v == 2:
        parts.append(("#c4384a", _s([(-5, 22), (5, 22), (6, 34), (0, 40), (-6, 34)]), 0))
    return parts


def _ring_path(x, y, r):
    return _p(_ring(x, y, r, 30), False)


def bear(v):
    """A bear's head with a muzzle, a bear's head, a bear's paw."""
    if v == 2:  # a paw, cut off, claws up
        paw = _s([(-20, 44), (-24, 10), (-30, -8), (-24, -22), (-8, -28), (10, -28), (24, -22), (30, -8), (24, 10), (20, 44)])
        claws = "".join(_p([(x - 4, -26), (x, -44), (x + 4, -26)]) for x in (-20, -7, 7, 20))
        return [("w", claws, 0), F(paw), L("M-14 -4Q-8 -12 -2 -4M2 -4Q8 -12 14 -4M-10 8Q0 0 10 8", 1), L("M-20 44L20 44", 1.4)]
    outline = _chain(("s", [(-48, 0), (-44, -10), (-30, -16), (-16, -24)]), ("p", [(-14, -34), (-4, -38), (0, -28)]),
                     ("s", [(0, -28), (16, -28), (30, -16), (36, 4)]), ("p", [(38, 30), (4, 30)]),
                     ("s", [(4, 30), (-6, 18), (-24, 14), (-40, 12), (-48, 6)]))
    parts = [F(outline), D(_circle(-20, -12, 2.4)), D(_circle(-46, -2, 3)), L("M-48 6L-34 7", 1), L("M-10 -30Q-8 -26 -10 -22", 0.8),
             L("M26 -10Q20 4 26 18M16 -6Q12 6 16 18", 0.8)]
    if v == 0:  # a muzzle of straps
        parts.append(("s#4a4a4a", "M-42 -10L-40 12M-30 -14L-28 14M-44 -4L-26 -6M-46 6L-28 8", 2.6))
    return parts


def spear(v):
    """A spear, point up; a lance with a pennon; two spears crossed."""
    def one():
        return [F(_p([(-2.5, -30), (2.5, -30), (3, 50), (-3, 50)])), F(_s([(0, -54), (7, -40), (6, -28), (0, -24), (-6, -28), (-7, -40)], True)),
                L("M0 -50L0 -28", 0.8), F(_p([(-5, -24), (5, -24), (4, -18), (-4, -18)]))]
    if v == 2:
        return moved(one(), 0, 0, 0.95, 32) + moved(one(), 0, 0, 0.95, -32)
    parts = one()
    if v == 1:  # a pennon below the point
        parts = [F(_p([(2.5, -16), (40, -10), (26, -4), (40, 2), (2.5, 6)]))] + parts
    return parts


# --- The list ---------------------------------------------------------------------------------

DRAWINGS = {
    "tree": tree, "leaf": leaf, "flower": flower, "garb": garb, "grapes": grapes, "fruit": fruit,
    "fish": fish, "escallop": escallop, "fountain": fountain, "ship": ship,
    "mount": mount, "tower": tower, "tools": tools, "gem": gem, "roundel": roundel, "flame": flame, "cup": cup, "sun": sun,
    "wheel": wheel, "key": key, "sword": sword, "book": book, "crown": crown, "star": lambda v: star(v), "crescent": lambda v: crescent(v),
    "bull": bull, "ram": ram, "boar": boar, "horse": horse, "stag": stag, "eagle": eagle, "martlet": martlet, "bee": bee,
    "wolf": wolf, "lion": lion, "bear": bear, "spear": spear,
}
VARIANTS = 3  # every kind has three drawings


def star(v):
    if v == 0:
        return [F(_star(0, 0, 5, 48, 19))]
    if v == 1:
        return [F(_star(0, 0, 6, 46, 21))]
    corners = []
    for i in range(16):
        a = math.radians(-90 + i * 22.5)
        r = (46 if i % 4 == 0 else 30) if i % 2 == 0 else 11
        corners.append((math.cos(a) * r, math.sin(a) * r))
    rays = "".join(_p([(0, 0), corners[i]], False) for i in range(0, 16, 2))
    return [F(_p(corners)), L(rays, 0.8)]


def _crescent(x, y, r, turn=0.0):
    """Horns up (turn 0); turn in degrees. Built from points, so it stays
    round wherever it is drawn."""
    big, small, lift = r, r * 0.79, r * 0.37
    # Where the two circles meet: the tips of the horns.
    tip_y = -((big * big - small * small - lift * lift) / (2 * lift)) - lift
    tip_x = math.sqrt(max(0.0, big * big - tip_y * tip_y))
    out_from, out_to = math.degrees(math.atan2(tip_y, -tip_x)), math.degrees(math.atan2(tip_y, tip_x))
    outer = _ring(0, 0, big, 40, out_from, out_to - 360)
    in_from = math.degrees(math.atan2(tip_y + lift, tip_x))
    in_to = 180.0 - in_from  # round the bottom, as the outer edge
    inner = _ring(0, -lift, small, 30, in_from, in_to)
    return _p(_move(_rot(outer + inner[1:-1], turn), x, y))


def crescent(v):
    if v == 0:
        return [F(_crescent(0, 6, 40))]
    if v == 1:  # horns to the right
        return [F(_crescent(-4, 0, 40, 90))]
    return [F(_crescent(0, 14, 34)), F(_star(0, -14, 5, 16, 6.5))]

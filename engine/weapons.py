"""Weapons and instruments slung over the shoulder in the portraits: spears
and polearms, bows and crossbows, a lute, bagpipes or a drum. Pure Python, no
Django; see docs/generator-design.md, "Looks and portraits".

slung() picks them from what someone owns (engine/looks.py). On the portrait
(engine/portrait.py) draw_back() lays them behind hair and body, so only what
rises above the shoulder shows, and draw_front() their strap or bowstring
across the chest, under the necklaces.
"""
import math

from .drawing import CX, HEIGHT, along, f_, mix, smooth, tint

# Owned weapons in the order they are shown; one of each group at most.
BOWS = ("longbow-composite", "longbow", "shortbow-composite", "shortbow", "crossbow-repeating-heavy", "crossbow-heavy", "crossbow-repeating-light",
        "crossbow-light")
SPEARS = ("halberd", "glaive", "guisarme", "ranseur", "longspear", "trident", "spear", "shortspear", "javelin")
ARROWS = ("arrows-20",)
INSTRUMENT_ITEMS = ("musical-instrument-masterwork", "musical-instrument-common")
# The instrument drawn for the subject of someone's best Perform skill: one
# that can be carried on the back; a lute for any other.
INSTRUMENTS = {"string": "lute", "wind": "bagpipes", "percussion": "drum"}
WORDS = {"longbow-composite": "a composite longbow", "longbow": "a longbow", "shortbow-composite": "a composite shortbow", "shortbow": "a shortbow",
         "crossbow-repeating-heavy": "a heavy repeating crossbow", "crossbow-heavy": "a heavy crossbow", "crossbow-repeating-light": "a repeating crossbow",
         "crossbow-light": "a light crossbow", "halberd": "a halberd", "glaive": "a glaive", "guisarme": "a guisarme", "ranseur": "a ranseur",
         "longspear": "a longspear", "trident": "a trident", "spear": "a spear", "shortspear": "a short spear", "javelin": "javelins",
         "lute": "a lute", "bagpipes": "bagpipes", "drum": "a drum"}

WOOD, STEEL, BRIGHT, DARK = "#6b4a2a", "#9aa1a8", "#d3dade", "#3e4348"
STRAP = "#5d3d24"
# Of weapons against their own measurements: about 6.5 picture units to the
# centimetre, a little under the 7.5 of the head and shoulders. Life size, a
# crossbow looked like a toy before; at full life size, long weapons left the
# picture by far. Everything slung stays within it.
SIZE = 2.6
# The top of the picture that weapons reach up to, and its sides.
TOP, EDGE = 8, 194
# How far a spear's or a polearm's head reaches past the end of its shaft.
HEADS = {"shortspear": 34, "spear": 46, "longspear": 58, "trident": 43, "halberd": 58, "glaive": 66, "guisarme": 52, "ranseur": 52}
# How far a head reaches out across its shaft, away from the head.
WIDE = {"halberd": 29, "ranseur": 15, "trident": 15, "guisarme": 9, "glaive": 9, "longspear": 9}
# Where weapons rise behind the shoulder (a share of its width), out beside
# hair that falls to the shoulders, and how far they lean outwards (degrees).
OUT, LEAN = 0.84, 4


def slung(rng, items, perform=None):
    """[{"kind": slug, "side": -1 or 1}]: a bow or crossbow on one shoulder, a
    spear on the other, an instrument on a shoulder left free; and whether a
    quiver shows (a bow with arrows and the other shoulder free). perform:
    the subject of the best Perform skill ("string", ...) or None."""
    bow = next((slug for slug in BOWS if slug in items), None)
    spear = next((slug for slug in SPEARS if slug in items), None)
    instrument = INSTRUMENTS.get(perform, "lute") if set(INSTRUMENT_ITEMS) & set(items) else None
    side = rng.choice((-1, 1))
    out = []
    for kind in (bow, spear, instrument):
        taken = {item["side"] for item in out}
        if kind and len(taken) < 2:
            out.append({"kind": kind, "side": -side if side in taken else side})
    quiver = bool(bow and not bow.startswith("crossbow") and len(out) == 1 and set(ARROWS) & set(items))
    return out, quiver


# --- Geometry --------------------------------------------------------------------------------

def _axis(x, y, turn, k=1.0):
    """A frame along a slung weapon: u runs up its length, v across it to the
    right, both k times as long. turn: the lean from upright, in radians,
    positive to the right."""
    du, dv = (math.sin(turn) * k, -math.cos(turn) * k), (math.cos(turn) * k, math.sin(turn) * k)

    def at(u, v=0.0):
        return x + u * du[0] + v * dv[0], y + u * du[1] + v * dv[1]
    return at


def _out(face):
    """How far from the middle weapons rise behind a shoulder: beside the hair,
    within the picture on the broadest shoulders."""
    return min(max(face.shoulder * OUT, face.skull + 40), 146)  # long hair reaches up to 37 past the skull


def _poly(at, points, closed=True):
    corners = [at(u, v) for u, v in points]
    return "M" + "L".join(f"{f_(a)} {f_(b)}" for a, b in corners) + ("Z" if closed else "")


def _ribbon(at, u0, u1, w0, w1, steps=8):
    """A rod from u0 to u1, w0 to w1 wide."""
    right = [at(u0 + (u1 - u0) * k / steps, (w0 + (w1 - w0) * k / steps) / 2) for k in range(steps + 1)]
    left = [at(u0 + (u1 - u0) * k / steps, -(w0 + (w1 - w0) * k / steps) / 2) for k in range(steps + 1)]
    return smooth(right) + "L" + smooth(left[::-1])[1:] + "Z"


def _shaft(s, at, u0, u1, width=6.0, colour=WOOD):
    s.path(_ribbon(at, u0, u1, width, width * 0.9), fill=colour, stroke=tint(colour, 0.45), width=1)
    s.path(smooth([at(u0, -width * 0.2), at(u1, -width * 0.2)]), stroke=mix(colour, "#f0d9a8", 0.4), width=1.1, opacity=0.8)


def _steel(s, d, width=1.0):
    s.path(d, fill=STEEL, stroke=DARK, width=width)


def _binding(s, at, u, width=6.0):
    s.path("".join(f"M{f_(at(u - k * 3, -width * 0.6)[0])} {f_(at(u - k * 3, -width * 0.6)[1])}L{f_(at(u - k * 3, width * 0.6)[0])} {f_(at(u - k * 3, width * 0.6)[1])}"
                   for k in range(3)), stroke="#2f2013", width=1.6)


def _leaf_head(s, at, u, length, wide):
    right = [(u, 2.8), (u + 0.2 * length, 2.6), (u + 0.3 * length, wide * 0.8), (u + 0.5 * length, wide), (u + 0.78 * length, wide * 0.5), (u + length, 0)]
    left = [(a, -b) for a, b in right[::-1][1:]]
    _steel(s, smooth([at(a, b) for a, b in right]) + "L" + smooth([at(a, b) for a, b in left])[1:] + "L" + f"{f_(at(u, -2.8)[0])} {f_(at(u, -2.8)[1])}Z")
    s.path(smooth([at(u + 0.25 * length, 0), at(u + 0.92 * length, 0)]), stroke=BRIGHT, width=1.1)
    s.path(smooth([at(u + 0.3 * length, 0.8), at(u + 0.85 * length, 0.6)]), stroke=DARK, width=0.7, opacity=0.6)


# --- Spears and polearms -------------------------------------------------------------------

def _spear(s, kind, side):
    f = s.face
    lean = (f.neck_y + 18) * math.tan(math.radians(LEAN))  # how far the top leans out
    out = min(_out(f), EDGE - SIZE * WIDE.get(kind, 8) - lean)  # a wide head stays within the picture
    at = _axis(CX + side * out, f.neck_y + 18, side * math.radians(LEAN), SIZE)
    reach = (f.neck_y + 18 - TOP) / (SIZE * math.cos(math.radians(LEAN)))  # from the shoulder to the top of the picture
    if kind == "javelin":  # three in a bundle
        for k, (lean, top) in enumerate(((-0.03, reach - 30), (0.0, reach - 24), (0.03, reach - 34))):
            one = _axis(*at(0, (k - 1) * 4), side * math.radians(LEAN) + lean, SIZE)
            _shaft(s, one, -50, top, 3.6)
            _leaf_head(s, one, top, 20, 3.4)
        return
    # Where the shaft ends: the head (HEADS long) reaches the top of the picture.
    length = reach - HEADS[kind]
    _shaft(s, at, -50, length + 2)
    _binding(s, at, length - 2)
    u = length
    edge = side  # blades face out, away from the head
    if kind in ("spear", "shortspear", "longspear"):
        _leaf_head(s, at, u, {"shortspear": 34, "spear": 46, "longspear": 58}[kind], {"shortspear": 6, "spear": 7.5, "longspear": 5.5}[kind])
        if kind == "longspear":  # lugs below the head
            _steel(s, _poly(at, [(u - 2, -2.5), (u + 6, -9), (u + 4, -2.5), (u + 4, 2.5), (u + 6, 9), (u - 2, 2.5)]), 0.9)
    elif kind == "trident":
        s.path(_ribbon(_axis(*at(u + 3), side * math.radians(LEAN) + math.pi / 2, SIZE), -13, 13, 4.5, 4.5, 2), fill=STEEL, stroke=DARK, width=1)
        for v, top in ((-11, 28), (0, 36), (11, 28)):
            s.path(_ribbon(at, u + 3, u + top, 3.2, 2.2, 3).replace("Z", "Z"), fill=STEEL, stroke=DARK, width=0.9)
            _steel(s, _poly(at, [(u + top - 2, v - 3.5 if v else -3.2), (u + top + 7, v), (u + top - 2, v + 3.5 if v else 3.2)]), 0.9)
    elif kind == "halberd":  # a spike, an axe blade and a hook at the back
        _steel(s, _poly(at, [(u, -3), (u + 58, 0), (u, 3)]), 0.9)
        blade = [(u + 12, 3), (u + 7, 14), (u + 6, 24), (u + 14, 29), (u + 28, 29), (u + 38, 25), (u + 40, 15), (u + 36, 3)]
        _steel(s, smooth([at(a, edge * b) for a, b in blade]) + "Z")
        s.path(smooth([at(a, edge * (b - 2.5)) for a, b in blade[2:7]]), stroke=BRIGHT, width=1.3)
        _steel(s, _poly(at, [(u + 18, -edge * 3), (u + 30, -edge * 15), (u + 27, -edge * 3)]), 0.9)
    elif kind == "glaive":  # a long single-edged blade
        blade = [(u, -edge * 3), (u, edge * 4), (u + 20, edge * 9), (u + 42, edge * 8), (u + 66, -edge * 1), (u + 52, -edge * 3.5)]
        _steel(s, smooth([at(a, b) for a, b in blade]) + "Z")
        s.path(smooth([at(a, b * 0.65) for a, b in blade[1:5]]), stroke=BRIGHT, width=1.2)
        _steel(s, _poly(at, [(u + 10, -edge * 3), (u + 16, -edge * 10), (u + 18, -edge * 3)]), 0.9)
    elif kind == "guisarme":  # a blade with a hook curving back
        blade = [(u, -edge * 3), (u, edge * 5), (u + 22, edge * 8), (u + 48, edge * 2), (u + 52, -edge * 2), (u + 36, -edge * 3.5)]
        _steel(s, smooth([at(a, b) for a, b in blade]) + "Z")
        s.path(smooth([at(u + 34, -edge * 3), at(u + 32, -edge * 12), at(u + 22, -edge * 16), at(u + 16, -edge * 13)]), stroke=DARK, width=4.6)
        s.path(smooth([at(u + 34, -edge * 3), at(u + 32, -edge * 12), at(u + 22, -edge * 16), at(u + 16, -edge * 13)]), stroke=STEEL, width=3)
        s.path(smooth([at(a, b * 0.6) for a, b in blade[1:4]]), stroke=BRIGHT, width=1.2)
    elif kind == "ranseur":  # a spike between two curved tines
        _steel(s, _poly(at, [(u, -3), (u + 52, 0), (u, 3)]), 0.9)
        for v in (-1, 1):
            tine = [at(u + 4, v * 3), at(u + 12, v * 12), at(u + 26, v * 15)]
            s.path(smooth(tine), stroke=DARK, width=4.4)
            s.path(smooth(tine), stroke=STEEL, width=2.8)
        s.path(smooth([at(u + 8, 0), at(u + 46, 0)]), stroke=BRIGHT, width=1)


# --- Bows and crossbows ----------------------------------------------------------------------

def _bow_tip(s, kind, side):
    f = s.face
    long = kind.startswith("longbow")
    return CX + side * min(_out(f) + 22, EDGE - 14), (TOP if long else 56)  # a longbow up to the top of the picture


def _string_rest(s, side):
    f = s.face
    return CX + side * (f.neck + 24), f.neck_y - 7


def _bow(s, kind, side):
    f = s.face
    composite = "composite" in kind
    tip = _bow_tip(s, kind, side)
    low = (CX + side * (_out(f) - 14), f.neck_y + 110)
    points, widths = [], []
    for k in range(13):
        t = k / 12
        x = low[0] + (tip[0] - low[0]) * t + side * 16 * math.sin(math.pi * t * 0.9)
        y = low[1] + (tip[1] - low[1]) * t
        if composite and t > 0.8:  # the tip curls back towards the string
            x -= side * 44 * (t - 0.8) ** 2 / 0.04 * 0.3
        points.append((x, y))
        widths.append(9.5 - 5 * t)
    colour = "#4a3524" if composite else "#8a5a2b"
    right = [(x + w, y) for (x, y), w in zip(points, widths)]
    left = [(x - w, y) for (x, y), w in zip(points, widths)]
    s.path(smooth(right) + "L" + smooth(left[::-1])[1:] + "Z", fill=colour, stroke=tint(colour, 0.45), width=1)
    s.path(smooth([(x - side * 1.2, y) for x, y in points[:-1]]), stroke=mix(colour, "#f0d9a8", 0.35), width=1.1, opacity=0.8)
    if composite:  # sinew bands and horn tips
        for k in (5, 8):
            x, y = points[k]
            s.path(f"M{f_(x - 7)} {f_(y)}L{f_(x + 7)} {f_(y)}", stroke="#c8b08a", width=3.2)
        x, y = points[-1]
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="4.2" fill="#e6dcc2" stroke="#6f6146" stroke-width="0.9"/>')
    rest = _string_rest(s, side)
    s.path(f"M{f_(points[-1][0])} {f_(points[-1][1])}L{f_(rest[0])} {f_(rest[1])}", stroke="#3a3326", width=2.2)
    s.path(f"M{f_(points[-1][0])} {f_(points[-1][1])}L{f_(rest[0])} {f_(rest[1])}", stroke="#e8dcc0", width=1.1)


def _quiver(s, side):
    f = s.face
    at = _axis(CX + side * _out(f), f.neck_y - 34, side * math.radians(10), SIZE)
    feathers = ("#d9d2c4", "#8a8277", "#9a3a2a")
    for k, v in enumerate((-6, -3, 0, 3, 6)):
        top = 30 + 4 * ((k * 7) % 3)
        s.path(smooth([at(-4, v), at(top, v * 1.3)]), stroke="#7a5634", width=1.8)
        colour = feathers[k % 3]
        for w in (-1, 1):
            vane = [at(top - 16, v * 1.3), at(top - 13, v * 1.3 + w * 4), at(top - 2, v * 1.3 + w * 3.4), at(top - 1, v * 1.3)]
            s.path(smooth(vane) + "Z", fill=colour, stroke=tint(colour, 0.5), width=0.6)
    s.path(_ribbon(at, -120, 2, 20, 21), fill="#5a3a22", stroke="#2f2013", width=1.1)
    s.path(_ribbon(at, -3, 3, 22, 22, 1), fill="#3f2816", stroke="#2f2013", width=0.8)
    s.path(smooth([at(-120, -6), at(-6, -6)]), stroke="#8a6a48", width=1.4, opacity=0.7)


def _crossbow(s, kind, side):
    """Slung across the back as it would be carried: the stock rising from the
    other hip, the prod behind the shoulder, tilted with the stock, its inner
    arm behind the head. The prod is about two thirds of life size, so that it
    stays within the picture."""
    f = s.face
    heavy, repeating = "heavy" in kind, "repeating" in kind
    turn = side * math.radians(24)  # the top leans out
    middle = (CX + side * min(f.skull + 24, 112), f.neck_y - 74)  # the prod's middle
    length = (HEIGHT + 30 - middle[1]) / (SIZE * math.cos(turn)) + 12
    at = _axis(middle[0] - (length - 12) * SIZE * math.sin(turn), HEIGHT + 30, turn, SIZE)
    reach = 48 if heavy else 41
    prod = STEEL if heavy else "#7a5634"
    _shaft(s, at, 0, length, 10 if heavy else 8.5)
    if repeating:  # the magazine on top, and its lever
        s.path(_ribbon(at, length - 52, length - 22, 15, 15, 2), fill="#4f3722", stroke="#2f2013", width=1)
        s.path(smooth([at(length - 50, 0), at(length - 28, side * 16)]), stroke=DARK, width=2.6)
    tips = []
    for v in (-1, 1):
        arm = [at(length - 12 - 10 * (k / 6) ** 2, v * reach * k / 6) for k in range(7)]
        s.path(smooth(arm), stroke=tint(prod, 0.45), width=13 if heavy else 11)
        s.path(smooth(arm), stroke=prod, width=10 if heavy else 8)
        tips.append(arm[-1])
    s.path(f"M{f_(tips[0][0])} {f_(tips[0][1])}L{f_(tips[1][0])} {f_(tips[1][1])}", stroke="#3a3326", width=2.6)
    s.path(f"M{f_(tips[0][0])} {f_(tips[0][1])}L{f_(tips[1][0])} {f_(tips[1][1])}", stroke="#e8dcc0", width=1.4)
    if heavy:  # the stirrup
        loop = [at(length - 4, -6), at(length + 12, -7), at(length + 16, 0), at(length + 12, 7), at(length - 4, 6)]
        s.path(smooth(loop), stroke=DARK, width=7)
        s.path(smooth(loop), stroke=STEEL, width=4.4)


# --- Instruments -------------------------------------------------------------------------

def _lute(s, side):
    """The neck and bent-back pegbox above the shoulder, the top of the body
    beside it."""
    f = s.face
    at = _axis(CX + side * min(_out(f) - 6, EDGE - 100), f.neck_y + 70, side * math.radians(12), SIZE)
    wood, dark = "#9a6a34", "#3f2a18"
    half = [(u, 32 * math.sin(math.pi * min(1.0, (u + 62) / 104)) ** 0.7) for u in range(-60, 44, 8)]
    s.path(smooth([at(u, w) for u, w in half]) + "L" + smooth([at(u, -w) for u, w in half[::-1]])[1:] + "Z", fill=wood, stroke=tint(wood, 0.45), width=1.1)
    s.path(smooth([at(u, -w * 0.55) for u, w in half[2:-1]]), stroke=mix(wood, "#f0d9a8", 0.35), width=2.4, opacity=0.6)
    s.path(_ribbon(at, 36, 108, 7.5, 6), fill=dark, stroke=tint(dark, 0.6), width=0.8)
    for k in range(4):  # frets
        s.path(smooth([at(48 + 14 * k, -3.6), at(48 + 14 * k, 3.6)]), stroke="#c8b08a", width=0.8)
    s.path("".join(f"M{f_(at(36, v)[0])} {f_(at(36, v)[1])}L{f_(at(108, v)[0])} {f_(at(108, v)[1])}" for v in (-1.8, 0, 1.8)), stroke="#e8dcc0", width=0.5)
    bend = _axis(*at(108), side * math.radians(12) - side * math.radians(70), SIZE)  # towards the head, inside the picture
    s.path(_ribbon(bend, 0, 20, 7, 5, 2), fill=dark, stroke=tint(dark, 0.6), width=0.8)
    for k in range(4):
        x, y = bend(4 + 4.4 * k, 4.8 if k % 2 else -4.8)
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="1.6" fill="#d9c8a0" stroke="#3f2a18" stroke-width="0.6"/>')


def _bagpipes(s, side):
    """Three drones rising over the shoulder from the bag under the arm."""
    f = s.face
    root = (CX + side * min(_out(f) - 2, EDGE - 40), f.neck_y + 70)
    for k, (lean, length) in enumerate(((-5, 62), (2, 78), (9, 94))):
        at = _axis(*root, side * math.radians(lean), SIZE)
        s.path(_ribbon(at, 0, length, 5.2, 4), fill="#3a2a1a", stroke="#1f150c", width=0.8)
        for u in (length * 0.45, length * 0.75):
            s.path(_ribbon(at, u - 1.6, u + 1.6, 6.6, 6.4, 1), fill="#e6dcc2", stroke="#6f6146", width=0.6)
        s.path(_ribbon(at, length - 2, length + 7, 6, 9.5, 2), fill="#e6dcc2", stroke="#6f6146", width=0.7)
    a, b = _axis(*root, side * math.radians(-5), SIZE)(40), _axis(*root, side * math.radians(9), SIZE)(58)
    s.path(smooth([a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 12), b]), stroke="#8a2a24", width=2.2)


def _drum(s, side):
    """A frame drum on the back: its rim and head above the shoulder."""
    f = s.face
    x, y = CX + side * min(max(_out(f) - 6, f.skull + 64), 140), f.neck_y - 46  # mostly beside long hair
    turn = -side * 58  # the top leans out, away from the head
    for rx, ry, fill, stroke in ((150, 56, "#7a5634", "#3f2a18"), (138, 46, "#d9c8a0", "#8a7550")):
        s.add(f'<ellipse cx="{f_(x)}" cy="{f_(y)}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="1.2" transform="rotate({turn} {f_(x)} {f_(y)})"/>')
    gleam = _axis(x, y, math.radians(turn) + math.pi / 2)
    s.path(smooth([gleam(-90, -12), gleam(60, -18)]), stroke="#efe4c8", width=8, opacity=0.5, blur=4)
    s.path("".join(f"M{f_(gleam(u, -51 * w)[0])} {f_(gleam(u, -51 * w)[1])}L{f_(gleam(u * 1.04, -55 * w)[0])} {f_(gleam(u * 1.04, -55 * w)[1])}"
                   for u, w in ((-114, 0.5), (-78, 0.85), (-36, 0.98), (6, 1.0), (48, 0.95), (90, 0.75), (120, 0.45))), stroke="#3f2a18", width=3.2)  # the tacks


def draw_back(s, gear, quiver=False):
    """Behind the hair and body: the weapons and instruments, and the
    bowstring as far as the shoulder."""
    for item in gear or ():
        kind, side = item["kind"], item["side"]
        if kind == "lute":
            _lute(s, side)
        elif kind == "bagpipes":
            _bagpipes(s, side)
        elif kind == "drum":
            _drum(s, side)
        elif kind in SPEARS:
            _spear(s, kind, side)
        elif kind.startswith("crossbow"):
            _crossbow(s, kind, side)
        else:
            _bow(s, kind, side)
            if quiver:
                _quiver(s, -side)


def _strap(s, side, colour=STRAP, width=10):
    f = s.face
    line = [(CX + side * (f.neck + 26), f.neck_y - 10), (CX + side * (f.neck * 0.3), f.neck_y + 60), (CX - side * f.shoulder * 0.62, HEIGHT + 12)]
    s.path(smooth(line), stroke=tint(colour, 0.45), width=width + 2.4)
    s.path(smooth(line), stroke=colour, width=width)
    s.path(smooth([(x - side * 3, y) for x, y in line]), stroke=mix(colour, "#e8dcc0", 0.45), width=0.9, opacity=0.7, extra=' stroke-dasharray="3 2.5"')
    x, y = along(line, 0.32)
    s.path(f"M{f_(x - 6)} {f_(y - 7)}h12v14h-12Z", stroke="#b8a06a", width=2)


def draw_front(s, gear, quiver=False):
    """Over the garment: a strap for each weapon, the string across the chest
    for a bow."""
    f = s.face
    for item in gear or ():
        kind, side = item["kind"], item["side"]
        if kind in SPEARS or kind.startswith("crossbow") or kind in INSTRUMENTS.values():
            _strap(s, side)
        else:
            rest = _string_rest(s, side)
            line = [rest, (CX - side * f.shoulder * 0.7, HEIGHT + 12)]
            s.path(smooth(line), stroke="#3a3326", width=2.4)
            s.path(smooth(line), stroke="#e8dcc0", width=1.2)
            if quiver:
                _strap(s, -side, "#4a3020", 8)

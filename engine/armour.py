"""The armour of the portraits: which one someone wears, its drawing and its
words. Pure Python, no Django; see docs/generator-design.md, "Looks and
portraits".

engine/looks.py picks the armour (WORN) and engine/portrait.py calls draw()
in place of the garment. Every armour of the SRD's table has a drawing of its
own; the necklaces are laid over it afterwards like over any garment.
"""
import math

from .cloth import body, cloth, folds
from .drawing import CX, HEIGHT, along, buckle, evenly, f_, mirror, mix, smooth, tint

# The armour someone owns, heaviest first: the first one owned is worn.
WORN = {"full-plate": "plate", "half-plate": "half_plate", "banded-mail": "banded", "splint-mail": "splint", "breastplate": "breastplate",
        "chainmail": "mail", "scale-mail": "scale", "chain-shirt": "chain_shirt", "hide": "hide", "studded-leather": "studded",
        "leather": "leather", "padded": "padded"}
STYLES = tuple(dict.fromkeys(WORN.values()))
WORDS = {"plate": "full plate", "half_plate": "half-plate armour", "banded": "banded mail", "splint": "splint mail", "breastplate": "a steel breastplate",
         "mail": "mail under a surcoat", "scale": "scale mail", "chain_shirt": "a chain shirt", "hide": "hide armour with a fur mantle",
         "studded": "studded leather armour", "leather": "leather armour", "padded": "a quilted padded coat"}

STEEL, BRIGHT, DARK = "#8d949b", "#b9c2ca", "#4b5157"
LEATHERS = ("#6e4a2c", "#5d3d24", "#7a5634", "#4f3722")
HIDES = ("#8a6a48", "#7a5c3c", "#9a7d5a", "#6d5a45")
QUILTS = ("#cfc4a8", "#b9ad90", "#8a7a5c", "#6b5a3c", "#4f6146", "#44586b", "#7a4a34")
SCALES = ("#8d949b", "#9a7038")  # steel, bronze


def worn(items):
    """The style of the heaviest armour among the items (slugs), or None."""
    return next((WORN[slug] for slug in WORN if slug in items), None)


# --- Parts --------------------------------------------------------------------------------

def _rivets(s, points, metal="#a9adb0", size=2.2):
    for x, y in points:
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="{f_(size)}" fill="{metal}" stroke="{tint(metal, 0.35)}" stroke-width="0.7"/>'
              f'<circle cx="{f_(x - size * 0.35)}" cy="{f_(y - size * 0.35)}" r="{f_(size * 0.35)}" fill="#ffffff" opacity="0.8"/>')


def _shine(s, name, top, side=-1, strength=0.5):
    """A blurred gleam down the lit side of a metal piece, inside its clip."""
    s.group(name)
    s.path(f"M{f_(CX + side * 44)} {f_(top + 12)}Q{f_(CX + side * 30)} {f_(top + 44)} {f_(CX + side * 40)} {HEIGHT}", stroke="#f1f5f8", width=8,
           opacity=strength, blur=4)
    s.end()


def _rings(s, name, top):
    """Mail: rows of rings, inside the clip name."""
    f = s.face
    s.group(name)
    rings = []
    for row in range(int((HEIGHT - top) / 5) + 2):
        y = top + row * 5
        rings += [f"M{f_(2 + col * 7 + (row % 2) * 3.5)} {f_(y)}a3 3 0 1 0 5.6 0" for col in range(57)]
    s.path("".join(rings), stroke="#34373b", width=0.9, opacity=0.75)
    s.path("".join(r.replace("a3 3 0 1 0 5.6 0", "a3 3 0 0 1 3 -2.6") for r in rings), stroke="#d7dbe0", width=0.6, opacity=0.6)
    s.path(f"M{f_(CX + f.shoulder * 0.7)} {f_(top + 30)}Q{f_(CX + f.shoulder * 0.55)} {f_(top + 90)} {f_(CX + f.shoulder * 0.6)} {HEIGHT}", stroke="#1f2124",
           width=30, opacity=0.35, blur=9)
    s.end()


def _mail_body(s, collar=3, dip=8, wide=4, name="cloth"):
    _right, d = body(s, collar, dip, wide=wide)
    cloth(s, d, "#83878c", name, rough=False, folds=())
    _rings(s, name, s.face.neck_y - 24)
    return _right, d


def _stitched(s, points, colour, closed=True):
    """A row of stitches just inside an edge."""
    s.path(smooth(points, closed), stroke=mix(colour, "#e8dcc0", 0.45), width=0.9, opacity=0.75, extra=' stroke-dasharray="3 2.5"')


def _inset(points, by):
    """The points moved towards their middle by a share."""
    mx, my = sum(x for x, _y in points) / len(points), sum(y for _x, y in points) / len(points)
    return [(x + (mx - x) * by, y + (my - y) * by) for x, y in points]


def under(s):
    """What lies under the shoulder plates (the town's tabard), once: set by
    engine/portrait.py as s.under."""
    job = getattr(s, "under", None)
    if job:
        s.under = None
        job()


def _pauldrons(s, colour, layers=3, edge=None, name="pauldron"):
    """Layered plates over the shoulders, the top one last. edge: a trim of
    that colour along the rim, inside the plate's own outline."""
    under(s)
    f = s.face
    n, base = f.neck, f.neck_y
    shapes = {}
    for side in (1, -1):
        for k in range(layers - 1, -1, -1):
            shape = [(CX + side * (n + 22 + 12 * k), base + 10 + 12 * k), (CX + side * (f.shoulder * 0.8 + 4 * k), base + 12 + 13 * k), (CX + side * (f.shoulder + 14), base + 44 + 22 * k),
                     (CX + side * (f.shoulder + 8), base + 72 + 22 * k), (CX + side * (f.shoulder * 0.66), base + 46 + 19 * k), (CX + side * (n + 24 + 12 * k), base + 34 + 13 * k)]
            label = f"{name}{'r' if side > 0 else 'l'}{k}"
            d = smooth(shape, True)
            cloth(s, d, mix(colour, BRIGHT, 0.5 - 0.15 * k), label, rough=False)
            if edge:  # half of a broad stroke along the outline, kept inside it
                s.path(d, stroke=tint(edge, 0.55), width=8, clip=label)
                s.path(d, stroke=edge, width=6, clip=label)
                s.path(d, stroke=tint(colour, 0.25), width=1.4, opacity=0.9)
            shapes[(side, k)] = shape
    return shapes


def _breastplate(s, wide=0.62, top=14, name="breast", colour=STEEL):
    """A shaped steel plate over the chest, with a ridge down the middle and a
    rolled edge at the top."""
    f = s.face
    n, base, out = f.neck, f.neck_y, f.shoulder
    half = [(0, base + top), (n * 0.8, base + top - 3), (n + 16, base + top - 9), (n + 32, base + top - 2), (out * wide, base + top + 30),
            (out * (wide - 0.03), base + top + 80), (out * (wide - 0.06), HEIGHT + 10)]
    right = [(CX + x, y) for x, y in half]
    d = smooth(mirror(right)[::-1][:-1] + right) + "Z"
    cloth(s, d, colour, name, rough=False)
    s.group(name)
    s.path(f"M{CX} {f_(base + top)}V{HEIGHT}", stroke=tint(colour, 0.45), width=1.4)
    s.path(f"M{CX + 2} {f_(base + top)}V{HEIGHT}", stroke=BRIGHT, width=1, opacity=0.6)
    s.path(smooth([(CX - 48, base + top + 30), (CX - 30, base + top + 64), (CX - 36, HEIGHT)]), stroke="#f1f5f8", width=9, opacity=0.55, blur=4)
    s.path(smooth([(CX + out * wide - 6, base + top + 34), (CX + out * wide - 14, HEIGHT)]), stroke=DARK, width=12, opacity=0.4, blur=5)
    s.end()
    edge = mirror(right[:4])[::-1][:-1] + right[:4]
    s.path(smooth(edge), stroke=tint(colour, 0.4), width=6)
    s.path(smooth(edge), stroke=mix(colour, BRIGHT, 0.6), width=3.6)
    return right


def _strap(s, a, b, colour="#5d3d24", width=9, at=0.5):
    s.path(smooth([a, b]), stroke=tint(colour, 0.5), width=width + 2)
    s.path(smooth([a, b]), stroke=colour, width=width)
    buckle(s, [a, b], at, width)


def _padded_collar(s, colour):
    f = s.face
    n, base = f.neck, f.neck_y
    collar = [(CX - n - 17, base - 4), (CX - n - 6, base - 30), (CX - n * 0.5, base - 15), (CX, base - 9), (CX + n * 0.5, base - 15), (CX + n + 6, base - 30),
              (CX + n + 17, base - 4), (CX + n * 0.5, base + 7), (CX, base + 11), (CX - n * 0.5, base + 7)]
    cloth(s, smooth(collar, True), tint(colour, 0.9), "pcollar", rough=False)
    s.group("pcollar")
    s.path("".join(f"M{f_(x)} {f_(base - 40)}V{f_(base + 14)}" for x in range(int(CX - n - 20), int(CX + n + 22), 7)), stroke=tint(colour, 0.6), width=1,
           opacity=0.7, extra=' stroke-dasharray="2 2"')
    s.end()


# --- The armours --------------------------------------------------------------------------

def draw(s, garment, necklaces=None):
    """The armour in place of the garment: garment["style"] is one of STYLES,
    "colour" the surcoat or cloth, "leather" the leather and "metal" the scales.
    necklaces: draws them; full plate lays them under its gorget and says
    so by returning True."""
    f = s.face
    style, colour, second = garment["style"], garment["colour"], garment["second"]
    leather = garment.get("leather") or LEATHERS[0]
    base, n, out = f.neck_y, f.neck, f.shoulder
    hang = folds(s, [(n + 30, base + 22), (n + 42, base + 60), (n + 38, HEIGHT)], [(26, base + 40), (32, base + 80), (28, HEIGHT)],
                 [(f.shoulder - 14, base + 46), (f.shoulder - 22, base + 80), (f.shoulder - 20, HEIGHT)])
    if style == "padded":  # a coat quilted in diamonds, with a standing collar
        _right, d = body(s, 4, 8, wide=4)
        cloth(s, d, colour, "cloth", rough=False, folds=hang[:2])
        s.group("cloth")
        size, puffs, seams = 22, [], []
        for row in range(-1, 8):
            for col in range(-10, 11):
                x, y = CX + col * size + (row % 2) * size / 2, base - 20 + row * size * 0.62
                puffs.append(f"M{f_(x - 5)} {f_(y - 2)}Q{f_(x - 2)} {f_(y - 6)} {f_(x + 2)} {f_(y - 4)}")
        for k in range(-14, 15):
            x = CX + k * size
            seams.append(f"M{f_(x - 200)} {f_(base - 20 - 200 * 1.24)}L{f_(x + 200)} {f_(base - 20 + 200 * 1.24)}")
            seams.append(f"M{f_(x + 200)} {f_(base - 20 - 200 * 1.24)}L{f_(x - 200)} {f_(base - 20 + 200 * 1.24)}")
        s.path("".join(seams), stroke=tint(colour, 0.55), width=5, opacity=0.35, blur=2)
        s.path("".join(puffs), stroke=mix(colour, "#fff3da", 0.45), width=4, opacity=0.5, blur=1)
        s.path("".join(seams), stroke=tint(colour, 0.5), width=1.1, opacity=0.85)
        s.path("".join(seams), stroke=mix(colour, "#efe4c8", 0.5), width=0.7, opacity=0.6, extra=' stroke-dasharray="2.5 2.5"')
        s.end()
        _padded_collar(s, colour)
    elif style in ("leather", "studded"):  # a hardened leather cuirass and shoulder caps over a tunic
        _right, d = body(s, 5, 20)
        cloth(s, d, colour, "cloth", folds=hang)
        half = [(0, base + 22), (n * 0.7, base + 16), (n + 10, base - 2), (n + 30, base + 6), (out * 0.62, base + 26), (out * 0.6, base + 80), (out * 0.56, HEIGHT + 10)]
        right = [(CX + x, y) for x, y in half]
        cuirass = mirror(right)[::-1][:-1] + right
        cloth(s, smooth(cuirass) + "Z", leather, "cuirass", rough=False)
        s.group("cuirass")
        for side in (-1, 1):
            s.spot(CX + side * 34, base + 66, 26, 22, mix(leather, "#f3dcb8", 0.45), 0.35 if side < 0 else 0.15, 7)
        s.path(smooth([(CX - out * 0.6, base + 104), (CX, base + 112), (CX + out * 0.6, base + 104)]), stroke=tint(leather, 0.5), width=1.4, opacity=0.8)
        s.end()
        _stitched(s, _inset(cuirass, 0.05), leather, closed=False)
        shapes = _pauldrons(s, leather, layers=2, name="cap")
        for (side, k), shape in shapes.items():
            if k == 0:
                _stitched(s, _inset(shape, 0.12), leather)
        if style == "studded":
            s.group("cuirass")
            studs = [(CX + x, y) for row, y in enumerate(range(int(base + 36), HEIGHT, 15)) for x in range(-150 + 7 * (row % 2), 151, 14)]
            _rivets(s, studs, size=2.1)
            s.end()
            for (side, k), shape in shapes.items():
                _rivets(s, evenly(_inset(shape[:4], 0.18), 5)[1:], size=1.9)
    elif style == "hide":  # rough hides sewn with thongs, fur over the shoulders
        _right, d = body(s, 6, 18, wide=6)
        cloth(s, d, colour, "cloth", folds=hang)
        s.group("cloth")
        for k in range(9):
            x, y = CX - out + (2 * out) * ((k * 0.37) % 1), base + 30 + 110 * ((k * 0.61) % 1)
            s.spot(x, y, 30, 22, tint(colour, 0.7) if k % 2 else mix(colour, "#e9dcc0", 0.3), 0.45, 9)
        for side in (-1, 1):
            seam = [(CX + side * 34, base + 40), (CX + side * 40, base + 80), (CX + side * 36, HEIGHT + 4)]
            s.path(smooth(seam), stroke=tint(colour, 0.45), width=1.6)
            for x, y in evenly(seam, 9)[1:-1]:
                s.path(f"M{f_(x - 4)} {f_(y - 3)}L{f_(x + 4)} {f_(y + 3)}M{f_(x + 4)} {f_(y - 3)}L{f_(x - 4)} {f_(y + 3)}", stroke="#3a2616", width=1.8)
        s.end()
        fur = mix(colour, "#3a2a1a", 0.35)
        low = [(0, base + 46), (n + 6, base + 40), (n + 60, base + 30), (out * 0.92, base + 36), (out + 8, base + 54), (out * 0.98, base + 20),
               (n + 50, base - 8), (n + 12, base - 30)]
        rim = [(0, base + 12), (n * 0.62, base + 4), (n + 4, base - 22)]
        right, edge = [(CX + x, y) for x, y in low], [(CX + x, y) for x, y in rim]
        outer, inner = mirror(right)[::-1][:-1] + right, mirror(edge)[::-1][:-1] + edge
        s.path(smooth(outer) + "L" + smooth(inner[::-1])[1:] + "Z", fill=tint(fur, 0.55))
        hairs = {}
        for _k in range(1100):
            share, deep = s.rng.random(), s.rng.random()
            (a, b), (c, e) = along(inner, share), along(outer, share)
            x, y, long = a + (c - a) * deep, b + (e - b) * deep, 7 + 7 * s.rng.random()
            way = math.atan2(e - b + 14, c - a) + s.wobble(0.4)
            tone = s.rng.random() - (x - CX) / 420
            shade = tint(fur, 0.6) if tone < 0.25 else fur if tone < 0.65 else mix(fur, "#e9dcc0", 0.35)
            hairs.setdefault(shade, []).append(f"M{f_(x)} {f_(y)}q{f_(math.cos(way) * long * 0.5 + s.wobble(1.5))} {f_(math.sin(way) * long * 0.5)} {f_(math.cos(way) * long)} {f_(math.sin(way) * long)}")
        for shade, lines in hairs.items():
            s.path("".join(lines), stroke=shade, width=1.6, opacity=0.9)
    elif style == "chain_shirt":  # mail without a surcoat, the quilted collar beneath showing
        right, _d = _mail_body(s, collar=6, dip=18)
        edge = mirror(right[:4])[::-1][:-1] + right[:4]
        _padded_collar(s, "#cfc4a8")
        s.path(smooth(edge), stroke=tint(leather, 0.5), width=6)
        s.path(smooth(edge), stroke=leather, width=4)
    elif style == "mail":
        _mail_body(s)
        front = [(CX + x, y) for x, y in ((0, base + 46), (n * 0.9, base + 40), (n + 12, base + 6), (n + 40, base + 8), (n + 52, base + 60), (n + 50, HEIGHT + 10))]
        cloth(s, smooth(mirror(front[2:])[::-1]) + "L" + smooth(mirror(front[:3])[::-1] + front[1:3])[1:] + "L" + smooth(front[2:])[1:] + "Z", colour, "tabard",
              folds=folds(s, [(26, base + 70), (30, HEIGHT)]))
    elif style == "scale":  # overlapping scales sewn on leather, the upper rows over the lower
        metal = garment.get("metal") or SCALES[0]
        _right, d = body(s, 5, 14, wide=5)
        cloth(s, d, tint(metal, 0.55), "cloth", rough=False)
        s.group("cloth")
        top = base - 26
        rows = list(range(int((HEIGHT - top) / 10) + 2))
        for row in rows[::-1]:
            y = top + row * 10
            light = mix(metal, BRIGHT if metal == STEEL else "#e0b56a", 0.35)
            shapes, gleams, ridges = [], [], []
            for col in range(-1, 30):
                x = col * 14 + (row % 2) * 7
                shapes.append(f"M{f_(x)} {f_(y)}L{f_(x)} {f_(y + 6)}Q{f_(x)} {f_(y + 14)} {f_(x + 7)} {f_(y + 16)}Q{f_(x + 14)} {f_(y + 14)} {f_(x + 14)} {f_(y + 6)}L{f_(x + 14)} {f_(y)}Z")
                gleams.append(f"M{f_(x + 3)} {f_(y + 4)}Q{f_(x + 3.2)} {f_(y + 11)} {f_(x + 7)} {f_(y + 13)}")
                ridges.append(f"M{f_(x + 7)} {f_(y + 3)}L{f_(x + 7)} {f_(y + 13)}")
            s.path("".join(shapes), fill=metal, stroke=tint(metal, 0.35), width=1)
            s.path("".join(ridges), stroke=tint(metal, 0.6), width=0.8, opacity=0.7)
            s.path("".join(gleams), stroke=light, width=1.4, opacity=0.85)
        s.path(f"M{f_(CX + out * 0.7)} {f_(base + 20)}Q{f_(CX + out * 0.55)} {f_(base + 80)} {f_(CX + out * 0.6)} {HEIGHT}", stroke="#1f2124", width=30, opacity=0.35, blur=9)
        s.end()
        _shine(s, "cloth", base)
        right, _d = body(s, 5, 14, wide=5)
        edge = mirror(right[:4])[::-1][:-1] + right[:4]
        s.path(smooth(edge), stroke=tint(leather, 0.5), width=7)
        s.path(smooth(edge), stroke=leather, width=5)
    elif style == "breastplate":  # a steel breastplate on straps over an arming coat
        _right, d = body(s, 5, 12, wide=3)
        cloth(s, d, colour, "cloth", rough=False, folds=hang[2:])
        s.group("cloth")
        s.path("".join(f"M{f_(CX + x)} {f_(base - 10)}V{HEIGHT}" for x in range(-190, 191, 11)), stroke=tint(colour, 0.6), width=1, opacity=0.45)
        s.end()
        right = _breastplate(s)
        for side in (-1, 1):
            a = (CX + side * (n + 30), base - 8)
            _strap(s, a, (CX + side * (n + 26), base + 22), leather, width=8, at=0.6)
        _rivets(s, [right[3], mirror(right[3:4])[0]], size=2.6)
    elif style == "splint":  # upright steel strips riveted to leather, mail at the neck
        _mail_body(s, wide=5)
        half = [(0, base + 14), (n * 0.8, base + 11), (n + 20, base + 2), (out * 0.66, base + 22), (out * 0.64, HEIGHT + 10)]
        right = [(CX + x, y) for x, y in half]
        outline = smooth(mirror(right)[::-1][:-1] + right) + "Z"
        cloth(s, outline, tint(leather, 0.7), "splints", rough=False)
        s.group("splints")
        strips, rivets = [], []
        for k in range(-12, 13):
            x = CX + k * 11.5
            strips.append(f"M{f_(x - 4.6)} {HEIGHT + 4}V{f_(base + 6)}Q{f_(x)} {f_(base)} {f_(x + 4.6)} {f_(base + 6)}V{HEIGHT + 4}Z")
            rivets += [(x, base + 14), (x, base + 72)]
        s.path("".join(strips), fill=STEEL, stroke=DARK, width=0.9)
        s.path("".join(f"M{f_(CX + k * 11.5 - 2.6)} {f_(base + 10)}V{HEIGHT}" for k in range(-12, 13)), stroke=BRIGHT, width=1.2, opacity=0.7)
        _rivets(s, rivets, size=1.6)
        s.path(f"M{f_(CX + out * 0.55)} {f_(base + 10)}V{HEIGHT}", stroke="#1f2124", width=26, opacity=0.35, blur=9)
        s.end()
        _shine(s, "splints", base)
        shapes = _pauldrons(s, STEEL, layers=2, name="spaulder")
        for (side, k), shape in shapes.items():
            if k == 0:
                _rivets(s, evenly(_inset(shape[:4], 0.2), 4)[1:-1], size=1.8)
    elif style == "banded":  # overlapping horizontal bands, mail at the neck
        _mail_body(s, wide=5)
        half = [(0, base + 12), (n * 0.8, base + 9), (n + 22, base + 2), (out * 0.68, base + 20), (out * 0.66, HEIGHT + 10)]
        right = [(CX + x, y) for x, y in half]
        cloth(s, smooth(mirror(right)[::-1][:-1] + right) + "Z", STEEL, "bands", rough=False)
        s.group("bands")
        for k in range(9):
            y = base + 4 + 16 * k
            band = [(CX - out, y + 14), (CX - out * 0.5, y + 4), (CX, y + 1), (CX + out * 0.5, y + 4), (CX + out, y + 14)]
            s.path(smooth([(x, b + 17) for x, b in band]), stroke=DARK, width=7, opacity=0.5, blur=2)
            s.path(smooth([(x, b + 14) for x, b in band]), stroke="#2c3034", width=1.3)
            s.path(smooth([(x, b + 2) for x, b in band]), stroke=BRIGHT, width=2, opacity=0.8)
            _rivets(s, [(CX + side * dx, y + 6 + (dx / out) ** 2 * 9) for side in (-1, 1) for dx in (16, out * 0.55)], size=1.7)
        s.end()
        _shine(s, "bands", base)
        _pauldrons(s, STEEL, layers=3, name="band")
    elif style == "half_plate":  # a breastplate and shoulder plates over mail
        _mail_body(s, wide=6)
        right = _breastplate(s, wide=0.6, top=16)
        _pauldrons(s, STEEL, layers=2, edge=second, name="pauldron")
        _rivets(s, [right[3], mirror(right[3:4])[0]], size=2.6)
    elif style == "plate":
        _right, d = body(s, 4, 10, wide=6)
        cloth(s, d, STEEL, "cloth", rough=False)
        _shine(s, "cloth", base + 30, strength=0.4)
        s.path(f"M{CX} {f_(base + 42)}V{HEIGHT}", stroke=DARK, width=1.2)
        s.path(f"M{CX - 46} {f_(base + 62)}Q{CX - 30} {f_(base + 90)} {CX - 40} {HEIGHT}", stroke="#f1f5f8", width=7, opacity=0.5, blur=4)
        shapes = _pauldrons(s, STEEL, layers=3, name="pauldron")
        for (side, k), shape in shapes.items():
            if k == 0:
                _rivets(s, evenly(_inset(shape[:4], 0.2), 4)[1:-1], size=2)
        under(s)
        if necklaces:  # the chain under the gorget, the pendant below it
            necklaces()
        gorget = [(CX - n - 21, base - 4), (CX - n - 7, base - 33), (CX, base - 12), (CX + n + 7, base - 33), (CX + n + 21, base - 4), (CX + 26, base + 34), (CX, base + 42),
                  (CX - 26, base + 34)]
        cloth(s, smooth(gorget, True), "#a3abb3", "gorget", rough=False)
        s.path(smooth(gorget[1:4]), stroke=second, width=3)
        _rivets(s, [(CX - n - 10, base + 2), (CX + n + 10, base + 2)], size=2.2)
        return bool(necklaces)

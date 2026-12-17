"""A bust portrait as SVG, put together from layers. Pure Python, no Django; see
docs/generator-design.md, "Looks and portraits".

The face is a set of measurements (Face): race, family, age and build move
them, and every part is placed by them. The outline, neck, beard and clothes
are drawn from the measurements. Head, eyes, nose, mouth and ears come in
types (TYPES), which differ in numbers only, so two types can be blended. Hair is made of panels of strands between guide lines (_strands), so
it follows any skull. Light falls from the upper left.

portrait(looks) takes the dict engine/looks.py makes.
"""
import math

from .drawing import CX, HEIGHT, WIDTH, compact, mirror, mix, smooth, tint
from .drawing import along as _along, f_ as _f, rgb as _rgb
from .armour import STYLES as ARMOUR, draw as draw_armour, under as _under
from .livery import draw as _livery
from .cloth import body as _body, cloth as _cloth, folds as _folds
from .jewellery import draw_brooches, draw_circlet, draw_earrings, leaf
from .jewellery import draw_necklaces as _draw_necklaces
from .weapons import draw_back as _gear_back, draw_front as _gear_front
from .rng import make_rng

# --- The types of each part --------------------------------------------------------------------

# What each type adds to the plain drawing. Ears are outlines: from the top of
# the attachment round to the bottom, outwards from the head.
TYPES = {
    "head": {
        "oval": {},
        "round": {"skull": 2, "cheek": 5, "jaw": 8, "chin": 5, "length": -10, "jaw_y": 0},
        "square": {"skull": 1, "cheek": 0, "jaw": 9, "chin": 8, "length": -2, "jaw_y": 6},
        "heart": {"skull": 5, "cheek": 3, "jaw": -5, "chin": -9, "length": 1, "jaw_y": -2},
        "long": {"skull": -5, "cheek": -6, "jaw": -1, "chin": 0, "length": 12, "jaw_y": 5},
        "angular": {"skull": -1, "cheek": 3, "jaw": -5, "chin": -7, "length": 7, "jaw_y": 1},
        "broad": {"skull": 4, "cheek": 7, "jaw": 8, "chin": 8, "length": -6, "jaw_y": 2},
        "small": {"skull": 5, "cheek": 5, "jaw": -3, "chin": -5, "length": -9, "jaw_y": -1},
        "heavy-jawed": {"skull": -3, "cheek": 3, "jaw": 10, "chin": 10, "length": 4, "jaw_y": 5}},
    "nose": {
        "straight": {},
        "hooked": {"length": 4, "tip": 4.5, "hump": 1, "bridge": 1.2, "wide": -0.8},
        "snub": {"length": -6, "tip": -3, "ball": 1, "bridge": -0.6, "nostril": 0.8},
        "broad": {"wide": 5, "bridge": 2.2, "ball": 1.6, "nostril": 0.4},
        "flat": {"wide": 3.6, "bridge": 0.6, "length": -3, "ridge": -0.6, "tip": -1.5, "nostril": 0.6},
        "narrow": {"wide": -3, "bridge": -1.8, "length": 2, "ridge": 0.2},
        "bulbous": {"wide": 3, "ball": 2.6, "length": 3, "bridge": 0.6, "nostril": 0.2, "tip": 1},
        "upturned": {"wide": 4.6, "length": -7, "tip": -4, "bridge": 3, "nostril": 1.9, "ridge": -0.3}},
    "eyes": {
        "almond": {"tilt": 1},
        "round": {"open": 1.9, "half": -1.4, "lift": 0.6},
        "hooded": {"open": -0.6, "hood": 1},
        "narrow": {"open": -1.9, "half": 1, "lift": -0.6},
        "downturned": {"tilt": -3.2, "half": 0.5},
        "slanted": {"tilt": 4.2, "half": 2, "open": 0.4, "lift": 0.4},
        "deep-set": {"open": -0.9, "half": -0.6, "hood": 0.7, "lift": -0.8},
        "big": {"open": 2.4, "half": 1.4, "lift": 0.8}},
    "mouth": {
        "even": {},
        "curved": {"wide": -3, "up": 1.6, "bow": 1, "low": 0.8},
        "wide": {"wide": 5, "up": -0.6, "low": -0.4},
        "full": {"wide": -1, "up": -0.4, "low": 3},
        "heavy": {"wide": 5, "up": 0.4, "low": 2.4}},
    "ears": {
        "plain": [(0, -19), (6, -25), (13, -21), (15, -9), (12, 6), (8, 18), (3, 23), (0, 17)],
        "attached": [(0, -19), (6, -24), (12, -20), (14, -9), (11, 5), (6, 13), (1, 17), (-1, 15)],
        "narrow": [(0, -22), (4, -29), (9, -26), (10, -11), (8, 6), (6, 19), (3, 25), (0, 18)],
        "standing out": [(0, -17), (10, -25), (18, -22), (20, -9), (16, 5), (10, 16), (4, 21), (0, 16)],
        "long-lobed": [(0, -19), (6, -24), (13, -20), (14, -9), (12, 5), (12, 20), (5, 29), (0, 19)]},
    # Pointed ears: the third point is the tip. looks["point"] says how far
    # someone's ears go this way: 1 for elves, less for half-elves, 0 for humans.
    "pointed": {
        "upright": [(0, -16), (9, -31), (23, -56), (20, -24), (14, -2), (8, 12), (3, 18), (0, 14)],
        "swept": [(0, -17), (15, -29), (41, -48), (27, -17), (15, 2), (8, 13), (3, 18), (0, 14)],
        "leaf-shaped": [(0, -18), (10, -32), (19, -46), (23, -21), (17, 0), (9, 14), (3, 20), (0, 15)],
        "sideways": [(0, -14), (18, -22), (47, -31), (28, -9), (15, 5), (8, 13), (3, 17), (0, 13)],
        "broad": [(0, -17), (14, -29), (32, -41), (28, -18), (20, 2), (11, 14), (4, 20), (0, 15)],
        "short": [(0, -18), (8, -26), (18, -34), (17, -17), (14, -2), (9, 11), (4, 18), (0, 15)]},
}


def typed(part, choice):
    """The numbers of a part: choice is (type, other type, share of the
    first)."""
    one, other, share = choice
    one, other = TYPES[part][one], TYPES[part][other]
    if part in ("ears", "pointed"):
        return [(a * share + c * (1 - share), b * share + d * (1 - share)) for (a, b), (c, d) in zip(one, other)]
    return {key: one.get(key, 0) * share + other.get(key, 0) * (1 - share) for key in {**one, **other}}


# --- The measurements ----------------------------------------------------------------------

class Face:
    """Where everything is. The shape numbers of the looks run from -1 to 1."""

    def __init__(self, looks):
        s = looks["shape"]
        male = looks["sex"] == "male"
        self.male, self.looks, self.s = male, looks, s
        full, muscle = looks["fullness"], looks["muscle"]
        self.full, self.muscle = full, muscle
        plump, gaunt = max(0.0, full), max(0.0, -full)
        self.plump, self.gaunt = plump, gaunt
        self.age = looks["age"]  # 0 young adult, 1 venerable
        width, jaw = s["face_width"], s["jaw"]
        chosen = looks.get("types") or {}
        self.types = {part: typed(part, chosen.get(part) or (next(iter(types)),) * 2 + (1,)) for part, types in TYPES.items()}
        self.point = looks.get("point") or 0
        self.ears = [(a + (c - a) * self.point, b + (d - b) * self.point) for (a, b), (c, d) in zip(self.types["ears"], self.types["pointed"])]
        self.ear_size = 1 + 0.12 * s["ears"] + 0.06 * looks["age"]
        head, nose = (lambda key: self.types["head"].get(key, 0)), self.types["nose"]
        self.crown = 74
        self.chin = 300 + 7 * s["face_length"] + head("length") + (4 if male else -3) + 2 * plump
        self.eye_y = 189 + 2 * s["face_length"]
        self.brow_y = self.eye_y - (17 if male else 20) + 2 * s["brow_height"] * -1
        self.nose_y = self.eye_y + 47 + 4 * s["nose_length"] + 0.3 * head("length") + nose.get("length", 0) + 2 * self.age
        self.mouth_y = self.nose_y + (self.chin - self.nose_y) * 0.36
        skull = 70 + 3 * width + head("skull") + (2 if male else 0)
        cheek = 71 + 4 * width + head("cheek") + 3 * s["cheekbones"] + 8 * plump - 1 * gaunt + (2 if male else 0)
        jaw_x = 56 + 4 * width + head("jaw") + 6 * jaw + 12 * plump - 5 * gaunt + (6 if male else -1) + 2 * muscle
        chin_x = 24 + 4 * s["chin"] + head("chin") + (5 if male else 0) + 11 * plump
        jaw_y = self.mouth_y - 4 + head("jaw_y") + 4 * self.age + 3 * plump
        self.jaw_x, self.jaw_y, self.cheek, self.skull, self.chin_x = jaw_x, jaw_y, cheek, skull, chin_x
        hollow = cheek - 3 - 5 * gaunt + 3 * plump
        self.side = [(0, self.crown), (skull * 0.42, self.crown + 5), (skull * 0.77, self.crown + 24), (skull * 0.96, self.crown + 57),
                     (skull, self.eye_y - 22), (cheek, self.eye_y + 12), (hollow, self.nose_y - 8),
                     (hollow * 0.52 + jaw_x * 0.48 + 1 - 2 * gaunt, (self.nose_y - 8 + jaw_y) / 2), (jaw_x, jaw_y), (jaw_x * 0.60 + chin_x * 0.42, self.chin - 15),
                     (chin_x, self.chin - 3), (chin_x * 0.45, self.chin + 1)]
        right = [(CX + x, y) for x, y in self.side]
        bottom = [(CX, self.chin + 1.5)]
        self.outline = right + bottom + mirror(right[1:])[::-1]
        self.neck = (43 if male else 32) + 7 * muscle + 8 * plump - 3 * gaunt
        self.shoulder = (164 if male else 134) + 12 * muscle + 10 * plump - 6 * gaunt
        self.neck_y = 349 + (3 if male else 0) + 5 * s["face_length"] + 0.7 * head("length") - 5 * plump - 4 * muscle
        # Other races: broader or slighter than humans, with a shorter neck.
        shoulder, neck, lower = looks.get("frame") or (0, 0, 0)
        self.shoulder, self.neck, self.neck_y = self.shoulder + shoulder, self.neck + neck, self.neck_y + lower
        # Grown women: 0 for everyone else and for anyone under 18.
        self.bust = 0 if male else looks.get("bust") or 0
        n, base, out = self.neck, self.neck_y, self.shoulder
        # The right edge of the neck and shoulder, and the line clothes lie on.
        self.neck_side = [(n - 1, self.chin - 46), (n - 0.5, self.chin + 2), (n + 4, base - 27), (n + 15, base - 9), (n + 44, base + 8), (out * 0.86, base + 34),
                          (out, base + 75), (out + 8, HEIGHT + 10)]
        self.collar_x, self.collar_y = n + 10, base - 21

    def over_shoulder(self, wide=0.0, thick=5.0):
        """The line of a garment from the neck over the shoulder and down,
        as the neck runs below it, but `thick` higher."""
        n, base, out = self.neck, self.neck_y, self.shoulder
        return [(self.collar_x, self.collar_y), (n + 18, base - 9 - thick), (n + 45, base + 7 - thick), (out * 0.86 + 2 + wide * 0.6, base + 31 - thick),
                (out * 0.99 + wide, base + 48), (out + 10 + wide, base + 84), (out + 18 + wide, HEIGHT + 10)]

    def edge(self, y):
        """Half the width of the head at a height."""
        side = self.side
        for (x1, y1), (x2, y2) in zip(side, side[1:]):
            if y1 <= y <= y2:
                return x1 + (x2 - x1) * (y - y1) / max(0.1, y2 - y1)
        return self.chin_x * 0.4


class _Sheet:
    """The drawing: the output, the random numbers and the skin's colours."""

    def __init__(self, looks):
        self.face = Face(looks)
        self.looks = looks
        self.rng = make_rng(looks["seed"], "portrait")
        self.id = f"p{looks['seed'] % 10 ** 8}"
        self.out, self.defs = [], []
        self.straps = False  # the straps of slung weapons are drawn
        skin = looks["skin"]
        dark = sum(_rgb(skin)) / 765
        self.skin = skin
        self.light = mix(skin, "#fff1dd", 0.30 if dark > 0.5 else 0.20)
        self.shade = tint(skin, 0.76, 0.64, 0.60)
        self.deep = tint(skin, 0.50, 0.36, 0.34)
        self.ink = tint(skin, 0.24, 0.15, 0.14)
        self.blush = mix(skin, "#b23a32", 0.36 if dark > 0.5 else 0.22)

    def add(self, text):
        self.out.append(text)

    def path(self, d, fill="none", stroke=None, width=1.0, opacity=1.0, blur=0, clip=None, extra=""):
        parts = [f'<path d="{compact(d)}"' + ("" if fill == "none" and stroke else f' fill="{fill}"')]
        if stroke:  # round caps and joins come from the picture (portrait())
            parts.append(f' stroke="{stroke}" stroke-width="{_f(width)}"')
        if opacity < 1:
            parts.append(f' opacity="{opacity:.2f}"')
        if blur:
            parts.append(f' filter="url(#{self.id}b{blur})"')
        if clip:
            parts.append(f' clip-path="url(#{self.id}{clip})"')
        self.add("".join(parts) + extra + "/>")

    def spot(self, x, y, rx, ry, fill, opacity, blur=5, turn=0):
        turned = f' transform="rotate({_f(turn)} {_f(x)} {_f(y)})"' if turn else ""
        self.add(f'<ellipse cx="{_f(x)}" cy="{_f(y)}" rx="{_f(rx)}" ry="{_f(ry)}" fill="{fill}" opacity="{opacity:.2f}"'
                 f' filter="url(#{self.id}b{blur})"{turned}/>')

    def clip(self, name, d):
        self.defs.append(f'<clipPath id="{self.id}{name}"><path d="{compact(d)}"/></clipPath>')

    def group(self, clip=None, opacity=1.0):
        extra = f' clip-path="url(#{self.id}{clip})"' if clip else ""
        self.add(f"<g{extra}" + (f' opacity="{opacity:.2f}"' if opacity < 1 else "") + ">")

    def end(self):
        self.add("</g>")

    def wobble(self, size):
        return (self.rng.random() - 0.5) * 2 * size


# Hair that hangs loose beside the face; a covered head hides it.
LOOSE = ("long", "waves", "shoulder", "bob", "half_up", "fringe", "temple_braids", "loose_back", "locks")
# Hair that a hat or a hood presses flat.
PRESSED = {"wild": "tousled", "shaved": "crop", "crown_braid": "swept"}


# --- Hair ------------------------------------------------------------------------------------

def _strands(sheet, guides, count, colours, width=1.1, loose=1.2, fill=True, ends=0.0, opacity=0.9, light=None):
    """A panel of hair: strands between neighbouring guide lines, which run
    from the root to the tip. colours: the hair's dict. ends: how much the
    strands differ in length. light: 0 (in shadow) to 1, by default by place."""
    rng = sheet.rng
    if fill:
        cut = [[_along(g, j / 5 * (1 - ends * 0.8)) for j in range(6)] for g in guides] if ends else guides
        edge = cut[0] + [g[-1] for g in cut[1:-1]] + cut[-1][::-1] + [g[0] for g in cut[1:-1]][::-1]
        sheet.path(smooth(edge, True), fill=colours["dark"])
    steps = 5
    batches = {}
    for k in range(count):
        at = (k + rng.random()) / count * (len(guides) - 1)
        i = min(int(at), len(guides) - 2)
        t = at - i
        stop = 1 - ends * rng.random()
        line = []
        sway = (rng.random() - 0.5) * 2 * loose
        for j in range(steps + 1):
            share = j / steps * stop
            (x1, y1), (x2, y2) = _along(guides[i], share), _along(guides[i + 1], share)
            bend = sway * math.sin(share * math.pi * 1.3 + k) * (0.3 + share)
            line.append((x1 + (x2 - x1) * t + bend, y1 + (y2 - y1) * t + bend * 0.4))
        middle = line[2]
        bright = light if light is not None else max(0.0, min(1.0, 0.62 - (middle[0] - CX) / 190 - (middle[1] - 150) / 700))
        throw = rng.random()
        if throw < 0.14 * (0.4 + bright):
            colour = colours["accent"]
        elif throw < 0.25 + 0.45 * bright:
            colour = colours["primary"]
        elif throw < 0.5 + 0.45 * bright:
            colour = colours["secondary"]
        else:
            colour = colours["strand"]
        if colours["grey"] and rng.random() < colours["grey"]:
            colour = mix(colours["silver"], colours["dark"], 0.45 * (1 - bright) * rng.random())
        size = round(width * (0.5 + rng.random()), 1)
        batches.setdefault((colour, size), []).append(smooth(line))
    for (colour, size), lines in batches.items():
        sheet.path("".join(lines), stroke=colour, width=size, opacity=opacity)


def _scalp(face, out=6.0, low=0.0):
    """Points over the skull from the left temple to the right, `out` away
    from it."""
    points = []
    for x, y in mirror([(CX + x, y) for x, y in face.side[1:5]])[::-1]:
        points.append((x - out * 0.9, y - out * 0.75 + low * (y - face.crown) / 80))
    points.append((CX, face.crown - out))
    for x, y in [(CX + x, y) for x, y in face.side[1:5]]:
        points.append((x + out * 0.9, y - out * 0.75 + low * (y - face.crown) / 80))
    return points


def _hairline(face, recede=0.0, peak=0.0):
    """The hairline from temple to temple."""
    f, top = face, face.crown + 35 - 3 * face.s["forehead"]
    deep = 24 * recede
    half = [(f.skull * 0.97, f.eye_y - 12), (f.skull * 0.86, f.eye_y - 36 - deep * 0.7), (f.skull * 0.62, top + 6 - deep),
            (f.skull * 0.3, top - 3 - deep * 0.35)]
    right = [(CX + x, y) for x, y in half]
    return mirror(right) + [(CX, top + 4 * peak - deep * 0.2)] + right[::-1]


def _hair_cap(sheet, colours, *, out=7.0, part=0.0, recede=0.0, sweep=0.0, count=230, fringe=0.0, low=0.0):
    """The hair over the skull, from a parting (-1 left to 1 right) down to
    the hairline and the temples. sweep: combed back (1) or falling (0)."""
    face, f = sheet.face, sheet.face
    line = _hairline(face, recede)
    top = _scalp(face, out, low)
    sheet.path(smooth([(x, y + 3) for x, y in line]), stroke=sheet.deep, width=8, opacity=0.4, blur=3)
    sheet.path(smooth(top + line[::-1], True), fill=colours["dark"])
    n = 9
    if sweep:
        guides = [[_along(line, k / (n - 1)), _blend(_along(line, k / (n - 1)), _along(top, k / (n - 1)), 0.5, lift=-5),
                   _along(top, k / (n - 1))] for k in range(n)]
        _strands(sheet, guides, count, colours, loose=1.0)
        return
    p, q = 0.5 + part * 0.16, 0.5 + part * 0.14
    for side in (0, 1):
        front = [_along(line, p + (side - p) * j / 5) for j in range(6)]
        back = [_along(top, q + (side - q) * j / 5) for j in range(6)]
        front = [(x, y + fringe * 22 * math.sin(math.pi * min(1, j / 4))) for j, (x, y) in enumerate(front)]
        guides = []
        for k in range(n):
            share = k / (n - 1)
            guides.append([_blend(a, b, share, lift=-3 * math.sin(math.pi * share)) for a, b in zip(front, back)])
        _strands(sheet, guides, count // 2, colours, loose=1.3)
    parting = smooth([_along(line, p), _blend(_along(line, p), _along(top, q), 0.55, lift=-3), _along(top, q)])
    sheet.path(parting, stroke=colours["dark"], width=5, opacity=0.55, blur=2)
    sheet.path(parting, stroke=mix(sheet.shade, colours["dark"], 0.35), width=1.4, opacity=0.9)


def _blend(one, other, share, lift=0.0):
    return (one[0] + (other[0] - one[0]) * share, one[1] + (other[1] - one[1]) * share + lift)


def _fall(face, bottom, out=12.0, inner=0.94, wide=0.0):
    """Guides for long hair on the right of the face, from the temple down."""
    x = face.skull
    start = face.eye_y - 62
    return [[(CX + x * 0.70, start - 6), (CX + x * inner, face.eye_y - 8), (CX + face.edge(face.nose_y) * inner + 3, face.nose_y + 8),
             (CX + x * 0.80 + wide * 0.3, face.chin + 6), (CX + x * 0.70 + wide * 0.4, bottom)],
            [(CX + x * 0.90, start - 12), (CX + x + out * 0.4, face.eye_y - 4), (CX + x + out * 0.6, face.nose_y + 10),
             (CX + x + out * 0.5 + wide * 0.6, face.chin + 8), (CX + x * 0.95 + out * 0.2 + wide * 0.6, bottom + 6)],
            [(CX + x * 0.99 + out * 0.7, start), (CX + x + out + 1, face.eye_y - 20), (CX + x + out * 1.3, face.nose_y + 6),
             (CX + x + out * 1.4 + wide, face.chin + 8), (CX + x + out * 0.9 + wide, bottom - 10)]]


def _both(sheet, guides, count, colours, **more):
    _strands(sheet, [mirror(g) for g in guides], count, colours, **more)
    _strands(sheet, guides, count, colours, **more)


def _hair_back(sheet, style, colours):
    face = sheet.face
    x = face.skull
    if style in ("long", "waves", "shoulder", "half_up", "fringe", "temple_braids", "loose_back", "locks"):
        bottom = 352 if style == "shoulder" else 415
        wide = {"waves": 16, "shoulder": 4}.get(style, 6)
        guides = []
        for k in range(7):
            at = k / 6 * 2 - 1
            guides.append([(CX + at * x * 0.9, face.crown + 30), (CX + at * (x + 12), face.eye_y + 20),
                           (CX + at * (x + 12 + wide * 0.6), face.chin), (CX + at * (x + 8 + wide), bottom - 8 * abs(at))])
        _strands(sheet, guides, 170, colours, width=1.4, loose=5 if style == "waves" else 2, light=0.12, ends=0.08)
    elif style in ("tail", "braid", "two_braids"):
        guides = [[(CX + at * x * 0.8, face.crown + 60), (CX + at * (face.neck + 9), face.chin - 10), (CX + at * (face.neck + 5), 385)]
                  for at in (-1, -0.4, 0.4, 1)]
        _strands(sheet, guides, 90, colours, width=1.3, light=0.12)
        # Gathered behind the ear and down into the braid.
        for side in {"two_braids": (-1, 1), "braid": (1,)}.get(style, ()):
            at, low = _braid_at(face, style) - BRAID_LEAN, face.chin + 8
            gathered = [[(x * 0.60, face.eye_y - 6), (face.jaw_x * 0.80, face.nose_y), (at - 12, face.chin - 22), (at - 7, low)],
                        [(x * 0.84, face.eye_y - 14), (x * 0.92, face.nose_y - 4), (at - 1, face.chin - 22), (at, low)],
                        [(x * 0.98, face.eye_y - 14), (x + 5, face.eye_y + 26), (at + 13, face.chin - 24), (at + 7, low)]]
            _strands(sheet, [[(CX + side * a, b) for a, b in guide] for guide in gathered], 80, colours, width=1.2, loose=1.0, light=0.62 if side < 0 else 0.38)


def _braid_at(face, style):
    """How far from the middle a braid hangs over the shoulder."""
    return face.neck + (24 if style == "two_braids" else 22)


# How much closer to the middle a braid starts than where it lies on the
# shoulder: it falls forward against the side of the neck, not through the air.
BRAID_LEAN = 13


def _braid(sheet, colours, x, top, bottom, size=13, lean=0, settle=None):
    """A plait hanging down at x: strands laid from either side to the middle
    in turn, over a dark ground. lean: how much closer to the middle it
    starts (against the side of the neck), coming out to x by settle (on the
    shoulder)."""
    span = max(1, (settle or top) - top)

    def at(y):
        t = min(1, max(0, (y - top) / span))
        return x - lean * (1 - t) ** 2

    y, side = top, 1
    start, end = top + size * 0.9, bottom + size * 0.6
    steps = [start + (end - start) * k / 12 for k in range(13)]
    edge = [(at(v) + size * (0.5 - 0.15 * k / 12), v) for k, v in enumerate(steps)]
    ground = [(at(start - size * 0.4), start - size * 0.4)] + edge + [(2 * at(v) - u, v) for u, v in edge[::-1]]
    sheet.path("M" + "L".join(f"{_f(u)} {_f(v)}" for u, v in ground) + "Z", fill=colours["dark"])
    while y < bottom:
        w = size * (1 - 0.30 * (y - top) / max(1, bottom - top))
        c = at(y)
        inner = [(c + side * w * 0.50, y - w * 0.40), (c + side * w * 0.34, y + w * 0.20), (at(y + w * 0.72) - side * w * 0.16, y + w * 0.72)]
        outer = [(c + side * w * 0.80, y - w * 0.20), (at(y + w * 0.5) + side * w * 1.02, y + w * 0.50), (at(y + w * 1.3) - side * w * 0.10, y + w * 1.30)]
        _strands(sheet, [inner, outer], 14, colours, width=1.1, loose=0.2, light=0.75 if side < 0 else 0.45)
        sheet.path(smooth(outer), stroke=colours["ink"], width=1, opacity=0.75)
        y, side = y + w * 0.52, -side
    y += size * 0.3
    x = at(y)
    _strands(sheet, [[(x - 4, y), (x - 6, y + 18)], [(x + 4, y), (x + 5, y + 20)]], 16, colours, ends=0.3)
    sheet.path(f"M{_f(x - 5)} {_f(y)}L{_f(x + 5)} {_f(y + 1)}", stroke="#5a3a26", width=4)


def _hair_front(sheet, style, colours):
    face = sheet.face
    x, recede = face.skull, sheet.looks["bald"]
    line_y = face.eye_y
    if style == "bald":
        # A shine on the bare skull and a trace of stubble over the ears.
        sheet.spot(CX - 22, face.crown + 24, 24, 11, sheet.light, 0.75, 5, -14)
        return
    if style == "crown":  # a bald crown with hair over the ears
        sheet.spot(CX - 20, face.crown + 22, 24, 11, sheet.light, 0.7, 5, -14)
        guides = [[(CX + x * 0.90, face.crown + 44), (CX + x + 4, face.eye_y - 22), (CX + x * 0.97, face.eye_y + 22)],
                  [(CX + x * 0.97, face.crown + 40), (CX + x + 11, face.eye_y - 26), (CX + x + 6, face.eye_y + 28)]]
        _both(sheet, guides, 60, colours, loose=2.0, ends=0.2, fill=False, opacity=0.8)
        _both(sheet, guides, 40, colours, loose=3.0, ends=0.3, fill=False, opacity=0.6)
        return
    temple = [[(CX + x * 0.86, line_y - 46), (CX + x * 0.96, line_y - 16), (CX + x * 0.95, line_y + 14)],
              [(CX + x + 3, line_y - 52), (CX + x + 6, line_y - 16), (CX + x + 1, line_y + 16)]]
    # Over the edge of the hair above, from the tips up, so that both run together.
    over = [[(CX + x * 0.96, line_y + 4), (CX + x * 0.95, line_y - 20), (CX + x * 0.88, line_y - 52)],
            [(CX + x + 3, line_y + 4), (CX + x + 6, line_y - 20), (CX + x + 3, line_y - 56)]]
    if style == "crop":
        _both(sheet, temple, 46, colours, ends=0.35, width=0.9, opacity=0.8)
        _hair_cap(sheet, colours, out=5, recede=recede, sweep=1, count=320)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "tousled":
        _both(sheet, temple, 46, colours, ends=0.3, loose=2)
        _hair_cap(sheet, colours, out=12, part=-0.5, recede=recede * 0.7, count=330, fringe=0.5)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
        for _k in range(16):  # loose hairs, lying the way the rest does
            at = 0.12 + 0.76 * sheet.rng.random()
            way = 1 if at > 0.42 else -1
            (sx, sy), (ex, ey) = _along(_scalp(face, 12), at), _along(_scalp(face, 14 + 3 * sheet.rng.random()), min(1, max(0, at + way * 0.10)))
            sheet.path(smooth([(sx, sy + 2), ((sx + ex) / 2, (sy + ey) / 2 - 3), (ex, ey)]), stroke=colours["strand"], width=0.9, opacity=0.7)
    elif style == "swept":
        _both(sheet, temple, 46, colours, ends=0.3)
        _hair_cap(sheet, colours, out=11, recede=recede, sweep=1, count=340)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "parted":  # short, combed over from a side parting
        _both(sheet, temple, 50, colours, ends=0.3, width=0.9)
        _hair_cap(sheet, colours, out=8, part=-0.95, recede=recede, count=340)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "topknot":
        _both(sheet, temple, 50, colours, ends=0.3, width=0.9)
        _hair_cap(sheet, colours, out=6, recede=recede, sweep=1, count=340)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "bowl":
        _hair_cap(sheet, colours, out=12, count=200)
        side = [[(CX + x * 0.72, face.brow_y - 34), (CX + x * 0.84, face.eye_y - 14), (CX + x * 0.90, face.eye_y + 22)],
                [(CX + x * 0.92, face.brow_y - 50), (CX + x + 8, face.eye_y - 16), (CX + x + 5, face.eye_y + 26)],
                [(CX + x + 8, face.brow_y - 42), (CX + x + 13, face.eye_y - 18), (CX + x + 9, face.eye_y + 24)]]
        _both(sheet, side, 70, colours, loose=1, ends=0.06)
        _fringe(sheet, colours)
    elif style == "fringe":  # long, with a fringe over the forehead
        _hair_cap(sheet, colours, out=11, count=220)
        _both(sheet, _fall(face, 425, out=11, wide=4), 130, colours, loose=2, ends=0.12)
        _fringe(sheet, colours)
    elif style in ("temple_braids", "loose_back"):  # long, combed back behind the ears
        _both(sheet, temple, 40, colours, ends=0.15)
        _hair_cap(sheet, colours, out=9, part=0.0, recede=recede, sweep=int(style == "loose_back"), count=340)
        if style == "loose_back":
            _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "two_braids":
        _both(sheet, temple, 40, colours, ends=0.15)
        _hair_cap(sheet, colours, out=9, count=300)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "tail":
        _both(sheet, temple, 40, colours, ends=0.2)
        _hair_cap(sheet, colours, out=8, recede=recede, sweep=1, count=340)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "shoulder":
        _hair_cap(sheet, colours, out=10, part=-0.25, recede=recede, count=300)
        _both(sheet, _fall(face, 348, out=11, wide=4), 120, colours, loose=2.4, ends=0.12)
    elif style == "bob":
        _hair_cap(sheet, colours, out=11, part=0.35, count=300)
        _both(sheet, _fall(face, 292, out=13, wide=0), 100, colours, loose=1.4, ends=0.12)
    elif style == "long":
        _hair_cap(sheet, colours, out=10, count=300)
        _both(sheet, _fall(face, 425, out=10, wide=4), 130, colours, loose=2, ends=0.12)
    elif style == "waves":
        _hair_cap(sheet, colours, out=13, part=0.3, count=300)
        _both(sheet, _fall(face, 430, out=16, wide=12), 160, colours, loose=6, ends=0.14)
    elif style == "half_up":
        _hair_cap(sheet, colours, out=10, sweep=1, count=330)
        _both(sheet, [[(a + 6, b) for a, b in g] for g in _fall(face, 405, out=9, inner=1.03, wide=4)], 80, colours, loose=3, ends=0.1)
    elif style == "braid":
        _both(sheet, temple, 40, colours, ends=0.15)
        _hair_cap(sheet, colours, out=9, recede=recede, sweep=1, count=340)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "curly":
        _curls(sheet, colours, 13, recede=recede)
    elif style == "curls":
        _curls(sheet, colours, 24, drop=95)
    elif style in ("bun", "crown_braid"):
        _both(sheet, temple, 40, colours, ends=0.15)
        _hair_cap(sheet, colours, out=8, recede=recede, sweep=1, count=340)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
        if style == "crown_braid":
            _plait(sheet, colours, [(CX + x * 1.02 * k / 6, face.crown + 44 - 27 * (1 - (k / 6) ** 2)) for k in range(-6, 7)])
    elif style == "wild":  # standing up in all directions
        _both(sheet, temple, 50, colours, ends=0.4, loose=3)
        line, top = _hairline(face, recede), _scalp(face, 27)
        guides = []
        for k in range(13):
            (a, b), (c, d) = _along(line, k / 12), _along(top, k / 12)
            c, d = c + sheet.wobble(7), d + sheet.wobble(5)
            guides.append([(a, b), ((a + c) / 2, (b + d) / 2 - 3), (c, d)])
        _hair_cap(sheet, colours, out=10, recede=recede, sweep=1, count=160)
        _strands(sheet, guides, 420, colours, loose=4, ends=0.5, fill=False)
        _both(sheet, over, 34, colours, ends=0.55, width=0.9, fill=False, opacity=0.8)
    elif style == "shaved":  # stubble at the sides, a strip left on top
        line, top = _hairline(face, recede), _scalp(face, 2)
        sheet.path(smooth(top + line[::-1], True), fill=colours["dark"], opacity=0.34, blur=2)
        dots = []
        for _k in range(420):
            share = sheet.rng.random()
            a, b = _blend(_along(line, share), _along(top, share), sheet.rng.random())
            dots.append(f"M{_f(a)} {_f(b)}l{_f(sheet.wobble(0.8))} -1.8")
        sheet.path("".join(dots), stroke=colours["dark"], width=0.8, opacity=0.6)
        crest = _scalp(face, 21)
        guides = []
        for k in range(7):
            (a, b), (c, d) = _along(line, 0.30 + 0.40 * k / 6), _along(crest, 0.33 + 0.34 * k / 6)
            guides.append([(a, b), ((a + c) / 2, (b + d) / 2 - 4), (c, d)])
        _strands(sheet, guides, 210, colours, loose=1.8, ends=0.12)
    elif style == "locks":  # thick twisted cords
        _hair_cap(sheet, colours, out=10, recede=recede, sweep=1, count=300)
        for side in (-1, 1):
            for k in (3, 2, 1, 0):
                a, low = x * (0.80 + 0.07 * k), 372 + 14 * ((k * 2 + (side > 0)) % 3)
                cord = [(CX + side * a, face.crown + 46 + 7 * k), (CX + side * (x + 1 + 5 * k), face.eye_y + 2), (CX + side * (x + 2 + 6 * k), face.chin - 10), (CX + side * (x - 3 + 8 * k), low)]
                left, right = [(a - 4.6, b) for a, b in cord], [(a + 4.6, b) for a, b in cord]
                _strands(sheet, [left, right], 18, colours, loose=0.8)
                sheet.path(smooth(left) + smooth(right), stroke=colours["ink"], width=0.9, opacity=0.7)
                turns = "".join(f"M{_f(a - 4)} {_f(b)}q4 4 8 1" for a, b in (_along(cord, 0.12 + 0.055 * j) for j in range(16)))
                sheet.path(turns, stroke=colours["ink"], width=0.8, opacity=0.5)


def _plait(sheet, colours, line, size=8):
    """A braid lying along a line."""
    points = [_along(line, k / 22) for k in range(23)]
    sheet.path(smooth(points[2:-2]), stroke=colours["dark"], width=size * 2)
    for k, ((a, b), (c, d)) in enumerate(zip(points, points[1:])):
        long = math.dist((a, b), (c, d)) or 1
        tx, ty = (c - a) / long, (d - b) / long
        side = 1 if k % 2 else -1

        def at(along_, out):
            return a + tx * along_ - ty * out * side, b + ty * along_ + tx * out * side
        guides = [[at(-3, -size), at(3, -size * 0.2), at(5, size * 0.8)], [at(long, -size), at(long + 4, -size * 0.1), at(long + 4, size)]]
        _strands(sheet, guides, 9, colours, loose=0.3)
        sheet.path(smooth(guides[0]), stroke=colours["ink"], width=0.8, opacity=0.6)


def _fringe(sheet, colours):
    """Hair from the crown down to just above the brows."""
    face = sheet.face
    guides = []
    for k in range(7):
        at = k / 3 - 1
        guides.append([(CX + at * face.skull * 0.60, face.crown + 14 + 10 * at * at), (CX + at * face.skull * 0.74, face.crown + 48 + 8 * at * at),
                       (CX + at * face.skull * 0.84, face.brow_y - 9 + 5 * at * at + sheet.wobble(1.5))])
    sheet.path(smooth([(x, y + 4) for x, y in (g[-1] for g in guides)]), stroke=sheet.deep, width=8, opacity=0.4, blur=3)
    _strands(sheet, guides, 190, colours, loose=1.6, ends=0.08)


def _bun(sheet, colours):
    """The knot, seen over the crown; drawn before the head."""
    face = sheet.face
    y = face.crown - 12
    for k in range(3):
        guides = [[(CX - 30 + 6 * k, y + 14), (CX - 22, y - 12 + 5 * k), (CX + 8, y - 19 + 7 * k), (CX + 29 - 4 * k, y + 2)],
                  [(CX - 24 + 6 * k, y + 18), (CX - 12, y + 2 + 4 * k), (CX + 8, y - 4 + 7 * k), (CX + 25 - 4 * k, y + 14)]]
        _strands(sheet, guides, 34, colours, loose=0.8)


def _curls(sheet, colours, out, drop=0.0, recede=0.0):
    """Curly hair standing `out` from the skull; drop: how far it hangs down
    at the sides, below the eyes."""
    face, rng = sheet.face, sheet.rng
    line = _hairline(face, recede)
    outer = []
    for k in range(15):
        x, y = _along(_scalp(face, out), k / 14)
        outer.append((x + sheet.wobble(3), y + sheet.wobble(3)))
    sides = []
    if drop:
        low = face.eye_y + drop
        sides = [(CX + face.skull + out + 4, face.eye_y + drop * 0.4), (CX + face.skull + out, low), (CX + face.edge(min(low, face.chin - 25)) + 2, low + 4),
                 (CX + face.skull * 0.96, face.eye_y + 6)]
    d = smooth(mirror(sides)[::-1] + outer + sides + line[::-1], True)
    sheet.path(d, fill=colours["dark"])
    rows = {}
    for _k in range(int(520 + 16 * out + 5 * drop)):
        if drop and rng.random() < drop / (drop + 110):
            side = -1 if rng.random() < 0.5 else 1
            at, deep = rng.random(), rng.random()
            y = face.eye_y - 10 + at * (drop + 12)
            near = face.edge(min(y, face.chin - 25)) * 0.97
            x = CX + side * (near + (face.skull + out + 4 - near) * deep)
        else:
            share = rng.random()
            x, y = _blend(_along(line, share), _along(outer, share), rng.random() ** 0.85)
        bright = 0.62 - (x - CX) / 190 - (y - 150) / 700
        pick = rng.random()
        colour = colours["accent"] if pick < 0.12 * bright else colours["primary"] if pick < 0.35 + 0.4 * bright else (
            colours["secondary"] if pick < 0.45 + 0.5 * bright else colours["strand"])
        if colours["grey"] and rng.random() < colours["grey"]:
            colour = mix(colours["silver"], colours["dark"], 0.5 * rng.random())
        size, turn = 3.0 + 3.2 * rng.random(), rng.random() * math.tau
        line_ = [(x + math.cos(turn + a) * size * (1 - 0.13 * j), y + math.sin(turn + a) * size * (1 - 0.13 * j)) for j, a in enumerate((0, 1.1, 2.2, 3.3, 4.4))]
        rows.setdefault(colour, []).append(smooth(line_))
    for colour, parts in rows.items():
        sheet.path("".join(parts), stroke=colour, width=1.2, opacity=0.85)


# --- The face --------------------------------------------------------------------------------

def _ears(sheet):
    face = sheet.face
    size = face.ear_size
    if face.point > 0.2:
        _pointed_ears(sheet)
        return
    for side in (-1, 1):
        x = CX + side * (face.edge(face.eye_y + 8) - 3)
        y = face.eye_y + 8
        points = face.ears
        out, tall = points[3][0] / 15, (points[6][1] - points[1][1]) / 48
        shape = [(x + side * a * size, y + b * size) for a, b in points]
        d = smooth(shape, True)
        sheet.path(d, fill=mix(sheet.skin, sheet.shade, 0.35 if side < 0 else 0.75), stroke=sheet.ink, width=1)
        inner = [(a * out, b * tall) for a, b in ((3, -15), (8, -19), (11, -14), (11, -4), (8, 5), (5, 10))]
        sheet.path(smooth([(x + side * a * size, y + b * size) for a, b in inner]), stroke=sheet.deep, width=1.2, opacity=0.75)
        sheet.path(smooth([(x + side * a * size, y + b * size) for a, b in [(4 * out, -6), (8 * out, -7), (7 * out, 0), (3, 4), (3, 9)]]),
                   stroke=sheet.deep, width=1.1, opacity=0.7)
        sheet.spot(x + side * 5 * size, y - 1, 3, 7, sheet.deep, 0.45, 2)


def _pointed_ears(sheet):
    """Drawn over the hair, so that they show through long hair: no line where
    they join the head."""
    face, size = sheet.face, sheet.face.ear_size
    y = face.eye_y + 8
    for side in (-1, 1):
        x = CX + side * (face.edge(y) - 3)

        def at(points):
            return [(x + side * a * size, y + b * size) for a, b in points]
        points = face.ears
        front, back = smooth(at(points[:3])), smooth(at(points[2:]))
        fill = mix(sheet.skin, sheet.shade, 0.22 if side < 0 else 0.6)
        sheet.path(front + "L" + back[1:] + "Z", fill=fill)
        sheet.path(front, stroke=sheet.ink, width=1.1)
        sheet.path(back, stroke=sheet.ink, width=1.1)
        # The hollow runs up towards the tip.
        tip, middle = points[2], (6, -6)

        def towards(point, share):
            return middle[0] + (point[0] - middle[0]) * share, middle[1] + (point[1] - middle[1]) * share
        hollow = [(4, 8), (3, -8), towards(points[1], 0.62), towards(tip, 0.74), towards(points[3], 0.62), towards(points[4], 0.62)]
        shape = smooth(at(hollow[:4])) + "L" + smooth(at(hollow[3:] + hollow[:1]))[1:] + "Z"
        sheet.path(shape, fill=sheet.deep, opacity=0.42, blur=1)
        sheet.path(smooth(at(hollow[1:4])), stroke=sheet.deep, width=1.1, opacity=0.8)
        sheet.path(smooth(at([towards(tip, 0.9), towards(points[3], 0.82), towards(points[4], 0.8)])), stroke=sheet.light, width=1.8, opacity=0.6, blur=1)


def _head(sheet):
    """The skin of the head with its light and shade."""
    f, s = sheet.face, sheet
    d = smooth(f.outline, True)
    s.clip("head", d)
    s.defs.append(f'<linearGradient id="{s.id}skin" x1="0.1" y1="0" x2="0.95" y2="0.75"><stop offset="0" stop-color="{s.light}"/>'
                  f'<stop offset="0.45" stop-color="{s.skin}"/><stop offset="1" stop-color="{mix(s.skin, s.shade, 0.75)}"/></linearGradient>')
    s.path(d, fill=f"url(#{s.id}skin)")
    s.group("head")
    # The turned side, the temples, the hollows of the cheeks, under the jaw.
    s.path(smooth([(CX + x, y) for x, y in f.side[2:]] + [(CX + f.chin_x * 0.5, f.chin - 12), (CX + f.jaw_x * 0.72, f.jaw_y - 8),
                                                        (CX + f.cheek * 0.80, f.nose_y - 22), (CX + f.cheek * 0.86, f.eye_y - 10),
                                                        (CX + f.skull * 0.78, f.crown + 50)], True), fill=s.shade, opacity=0.85, blur=9)
    s.path(smooth(mirror([(CX + x, y) for x, y in f.side[5:]]) + [(CX - f.jaw_x * 0.80, f.jaw_y - 2), (CX - f.cheek * 0.9, f.nose_y - 16)], True),
           fill=s.shade, opacity=0.6, blur=5)
    hollow = 0.16 + 0.5 * f.gaunt + 0.12 * f.age + 0.10 * max(0, f.s["cheekbones"])
    for side, more in ((-1, 0.0), (1, 0.18)):
        s.path(smooth([(CX + side * f.cheek * 0.93, f.eye_y + 30), (CX + side * f.cheek * 0.66, f.nose_y + 4),
                       (CX + side * f.cheek * 0.54, f.mouth_y - 2), (CX + side * f.jaw_x * 0.82, f.mouth_y - 8),
                       (CX + side * f.cheek * 0.95, f.nose_y - 8)], True), fill=s.deep, opacity=min(0.75, hollow + more), blur=7)
        s.spot(CX + side * f.skull * 0.88, f.eye_y - 28, 9, 22, s.shade, 0.35 + more + 0.2 * f.gaunt, 7)
        s.spot(CX + side * 45, f.eye_y + 34, 20, 12, s.blush, 0.45 - 0.15 * f.gaunt + 0.2 * f.plump, 9)
        s.spot(CX + side * 47, f.eye_y + 21, 16, 5, s.light, 0.55 if side < 0 else 0.28, 5, side * -18)
    s.spot(CX - 20, f.brow_y - 32, 36, 18, s.light, 0.60, 9)
    s.spot(CX - 6, f.chin - 13, 12, 7, s.light, 0.45, 5)
    s.path(smooth([(CX - f.jaw_x * 0.8, f.jaw_y + 12), (CX - f.chin_x * 0.9, f.chin - 5), (CX, f.chin - 2), (CX + f.chin_x, f.chin - 5),
                   (CX + f.jaw_x * 0.85, f.jaw_y + 8), (CX + f.jaw_x, f.chin + 20), (CX - f.jaw_x, f.chin + 20)], True),
           fill=s.deep, opacity=0.40, blur=4)
    if f.plump > 0.35:  # the cheeks over the corners of the mouth
        for side in (-1, 1):
            s.path(smooth([(CX + side * 30, f.mouth_y - 10), (CX + side * 36, f.mouth_y + 6), (CX + side * 32, f.mouth_y + 18)]),
                   stroke=s.deep, width=3, opacity=0.35 * f.plump, blur=2)
    s.end()
    s.path(d, stroke=s.ink, width=1.3, opacity=0.85)


def _eye(sheet, side):
    s, f, looks = sheet, sheet.face, sheet.looks
    shape = f.s
    ex = CX + side * (32.5 + 2.5 * shape["eye_spacing"] + 0.8 * shape["face_width"])
    ey = f.eye_y
    kind = (lambda key: f.types["eyes"].get(key, 0))
    half = 14.5 + 1.2 * shape["eye_size"] + kind("half")
    open_ = 6.6 + kind("open") + 1.1 * shape["eye_size"] + (0 if f.male else 0.9) - 1.5 * f.age - 0.8 * f.plump
    tilt = 1.6 * shape["eye_tilt"] + 0.8 + kind("tilt")
    fold = max(0.0, shape["eye_fold"])
    inner, outer = (ex - side * half, ey + 2 + fold), (ex + side * half, ey - tilt + 1.2 * f.age)
    up1, up2 = (inner[0] + side * 6, ey - open_ * 1.25), (outer[0] - side * 8, ey - open_ * 1.45 + (1.2 * f.age))
    low1, low2 = (outer[0] - side * 5, ey + open_ * 0.80), (inner[0] + side * 9, ey + open_ * 1.0)

    def p(point):
        return f"{_f(point[0])} {_f(point[1])}"
    upper = f"M{p(inner)}C{p(up1)} {p(up2)} {p(outer)}"
    ball = f"{upper}C{p(low1)} {p(low2)} {p(inner)}Z"
    name = "eyel" if side < 0 else "eyer"
    s.clip(name, ball)
    # The socket
    s.spot(ex - side * 6, ey - 9, 17, 7, s.deep, 0.34 + 0.16 * f.age + 0.22 * f.gaunt + (0.10 if side > 0 else 0), 4, side * 8)
    s.spot(ex - side * 12, ey + 1, 6, 9, s.deep, 0.34, 4)
    s.spot(ex, ey + 12, 14, 5, s.shade, 0.50 + 0.35 * f.age + 0.35 * f.gaunt, 3)
    s.spot(ex + side * 3, ey - 12, 11, 3, s.light, 0.35 * (1 - 0.6 * f.age), 2, side * 6)
    s.path(ball, fill="#e6ddd0")
    s.group(name)
    iris, ix, iy, r = looks["eyes"], ex - 0.4, ey - 0.9, 6.7
    s.defs.append(f'<radialGradient id="{s.id}iris{name}" cx="0.5" cy="0.62" r="0.55"><stop offset="0.25" stop-color="{mix(iris, "#ffe9b8", 0.35)}"/>'
                  f'<stop offset="0.72" stop-color="{iris}"/><stop offset="1" stop-color="{tint(iris, 0.35)}"/></radialGradient>')
    s.spot(inner[0], ey + 1, 4, 4, "#b98074", 0.6, 2)
    s.spot(outer[0], ey, 5, 5, "#8f7f74", 0.55, 2)
    s.add(f'<circle cx="{_f(ix)}" cy="{_f(iy)}" r="{r}" fill="url(#{s.id}iris{name})"/>')
    rays = "".join(f"M{_f(ix + math.cos(a) * 3)} {_f(iy + math.sin(a) * 3)}L{_f(ix + math.cos(a) * 6)} {_f(iy + math.sin(a) * 6)}"
                   for a in (k * math.tau / 18 for k in range(18)))
    s.path(rays, stroke=tint(iris, 0.5), width=0.4, opacity=0.6)
    s.add(f'<circle cx="{_f(ix)}" cy="{_f(iy)}" r="2.7" fill="#0d0908"/>')
    s.path(upper, stroke="#1a0f0c", width=5.5, opacity=0.50, blur=2)
    s.add(f'<circle cx="{_f(ix - 2.1)}" cy="{_f(iy - 2.3)}" r="1.3" fill="#fffdf6" opacity="0.92"/>')
    s.add(f'<circle cx="{_f(ix + 2.2)}" cy="{_f(iy + 2.4)}" r="0.7" fill="#fffdf6" opacity="0.35"/>')
    s.end()
    # The lids
    s.path(upper, stroke=tint(s.ink, 0.7), width=1.9 if f.male else 2.3)
    if not f.male:
        for k in range(6):
            t = 0.45 + k * 0.1
            a = [(1 - t) ** 3 * i + 3 * (1 - t) ** 2 * t * j + 3 * (1 - t) * t * t * m + t ** 3 * n
                 for i, j, m, n in zip(inner, up1, up2, outer)]
            s.path(f"M{p(a)}l{_f(side * (1 + k * 0.5))} {_f(-2.6)}", stroke=tint(s.ink, 0.7), width=0.8, opacity=0.8)
    s.path(f"M{p(outer)}C{p(low1)} {p(low2)} {p(inner)}", stroke=s.deep, width=0.9, opacity=0.75)
    hood = kind("hood")
    if hood > 0.4:  # the skin above hangs over the lid
        over = [(inner[0] + side * 3, ey - open_ * 0.9 - 2), (ex, ey - open_ - 2.2), (outer[0] - side * 2, outer[1] - 2.5), (outer[0] + side * 4, outer[1] + 2),
                (outer[0] + side * 2, outer[1] - 6), (ex, ey - open_ - 8)]
        s.path(smooth(over, True), fill=mix(s.skin, s.shade, 0.35), opacity=0.8 * hood, blur=1)
        s.path(smooth(over[:4]), stroke=s.deep, width=1.5, opacity=0.75 * hood)
    lift = (4.2 + kind("lift") - 2.6 * fold - 1.2 * f.age) * (1 - 0.6 * hood)
    s.path(f"M{_f(inner[0] + side * 1)} {_f(inner[1] - lift * 0.7)}C{_f(up1[0])} {_f(up1[1] - lift)} {_f(up2[0])} {_f(up2[1] - lift)} "
           f"{_f(outer[0] + side * 2)} {_f(outer[1] - lift * 0.4 + 1.5 * f.age)}", stroke=s.deep, width=1.1, opacity=0.85 - 0.4 * fold)
    if f.age > 0.25 or f.gaunt > 0.4:  # bags
        s.path(smooth([(ex - side * 12, ey + 8), (ex - side * 2, ey + 13 + 2 * f.age), (ex + side * 11, ey + 9)]), stroke=s.deep,
               width=1.1, opacity=0.25 + 0.45 * f.age)
    return ex


def _brow(sheet, side, ex, colours):
    s, f = sheet, sheet.face
    thick = (4.0 if f.male else 2.5) + 1.2 * f.s["brows"] + 0.6 * f.age * f.male
    y, arch = f.brow_y, (2.0 if f.male else 4.0) + 1.5 * f.s["brow_arch"]
    line = [(ex - side * 17, y + 3.5), (ex - side * 5, y - arch * 0.5), (ex + side * 9, y - arch), (ex + side * 21, y + 3.5)]
    s.path(smooth([(x, b - thick * 0.45) for x, b in line] + [(x, b + thick * (0.5 - 0.12 * k)) for k, (x, b) in enumerate(line)][::-1], True),
           fill=colours["dark"], opacity=0.5, blur=1)
    lines = {}
    for _k in range(int(34 + 13 * thick)):
        t = s.rng.random()
        x, b = _along(line, t)
        taper = math.sin(min(1, 0.35 + t * 0.9) * math.pi) * 0.6 + 0.45
        b += (s.rng.random() - 0.5) * thick * 1.5 * taper
        lean = 1.2 - 1.15 * t  # upright at the nose, flat at the tail
        length = 4.5 + 2.5 * s.rng.random()
        colour = colours["silver"] if s.rng.random() < colours["grey"] * 0.8 else (
            colours["dark"] if s.rng.random() < 0.6 else colours["secondary"])
        lines.setdefault(colour, []).append(
            f"M{_f(x)} {_f(b + 1)}q{_f(side * length * 0.3)} {_f(-length * lean * 0.6)} {_f(side * length)} {_f(-length * lean * 0.5 + 0.8 * t)}")
    for colour, parts in lines.items():
        s.path("".join(parts), stroke=colour, width=0.9, opacity=0.85)


def _nose(sheet):
    s, f = sheet, sheet.face
    y, top = f.nose_y, f.eye_y - 8
    kind = (lambda key: f.types["nose"].get(key, 0))
    tip, hump, ball = kind("tip"), kind("hump"), kind("ball")
    wide = 13.0 + 2.2 * f.s["nose_width"] + kind("wide") + (1.8 if f.male else 0) + 1.2 * f.age
    bridge = 5.8 + 1.4 * f.s["nose_bridge"] + kind("bridge") + (0.8 if f.male else 0)
    bend = 2.6 * f.s["nose_bend"]
    middle = top + (y - top) * 0.45
    # The shaded flank and the lit ridge
    s.path(smooth([(CX + bridge * 0.7, top), (CX + bridge + 1 + bend, middle), (CX + wide * 0.72, y - 8), (CX + wide * 1.05, y - 1),
                   (CX + wide * 1.25, y - 6), (CX + bridge + 10, middle), (CX + bridge + 9, top)], True), fill=s.deep, opacity=0.42, blur=4)
    s.path(smooth([(CX - bridge - 1, top), (CX - bridge - 1 + bend, middle), (CX - wide * 0.8, y - 9), (CX - bridge - 8, middle)], True),
           fill=s.shade, opacity=0.55, blur=3)
    s.path(smooth([(CX - 1.5, top + 2), (CX - 1.5 + bend, middle), (CX - 2, y - 14)]), stroke=s.light, width=5, opacity=0.65 + 0.4 * min(0, kind("ridge")), blur=3)
    s.spot(CX - 2.5, y - 9 + tip * 0.6, 5.5 + 1.5 * ball, 4.5 + ball, mix(s.light, "#ffffff", 0.2), 0.75, 3)
    s.spot(CX, y - 4, wide * 0.8, 6, s.blush, 0.35, 4)
    s.spot(CX + 2, y + 6, wide * 0.95, 4.5, s.deep, 0.50, 3)  # its shadow on the lip
    # One flank of the bridge in ink, with the hump if there is one.
    s.path(smooth([(CX + bridge + 1, top + 3), (CX + bridge + 1.5 + 3.5 * hump + bend, middle - 3), (CX + bridge + 0.5 + bend * 0.4 + 1.2 * hump, middle + 9),
                   (CX + wide * 0.60, y - 12)]), stroke=s.deep, width=1.2, opacity=max(0.1, 0.42 + 0.3 * hump + 0.4 * kind("ridge")))
    if ball > 0.5:  # a round tip
        for side in (-1, 1):
            s.path(smooth([(CX + side * 4, y - 13), (CX + side * (6.5 + ball), y - 8), (CX + side * (5.5 + ball), y - 2.5)]), stroke=s.deep, width=1.1,
                   opacity=0.28 * min(1.6, ball))
    open_ = 1 + 0.45 * kind("nostril")
    for side in (-1, 1):
        s.path(smooth([(CX + side * (wide - 3), y - 11), (CX + side * wide * 1.02, y - 6), (CX + side * wide, y + 0.5), (CX + side * (wide - 4.5), y + 1.6)]),
               stroke=s.ink, width=1.25, opacity=0.75 if side > 0 else 0.55)
        s.path(smooth([(CX + side * 4.2, y + 0.8), (CX + side * (wide * 0.5), y - 2.4 * open_), (CX + side * (wide - 4.2), y + 0.4), (CX + side * wide * 0.52, y + 1.8)], True),
               fill=s.ink, opacity=0.85)
    s.path(smooth([(CX - 6, y + 0.8 + 0.2 * tip), (CX - 3, y + 2.8 + 0.8 * tip), (CX + 3, y + 2.8 + 0.8 * tip), (CX + 6, y + 0.8 + 0.2 * tip)]), stroke=s.ink, width=1.1,
           opacity=0.65 + 0.04 * max(0, tip))
    if f.s["nose_bend"] > 0.6 or f.s["nose_bridge"] > 0.7:  # a hump
        s.spot(CX + bend, middle - 2, 5, 5, s.light, 0.5, 2)


def _mouth(sheet):
    s, f = sheet, sheet.face
    kind = (lambda key: f.types["mouth"].get(key, 0))
    bow = kind("bow")
    y, wide = f.mouth_y, 24 + 2.5 * f.s["mouth_width"] + kind("wide") + (1.5 if f.male else 0)
    lips = (0.55 if f.male else 0.85) + 0.30 * f.s["lips"] - 0.25 * f.age
    up, low = max(1.5, 6.0 * lips + 1.5 + kind("up")), max(2.5, 8.5 * lips + 2 + kind("low"))
    corner = y - 0.9 + 1.3 * f.age - 1.3 * f.s["mouth_curve"]
    dark = sum(_rgb(s.skin)) / 765 < 0.45
    red = mix(s.skin, "#8e3430", (0.30 if f.male else 0.46) - 0.12 * f.age)
    red = mix(red, s.deep, 0.25) if dark else red
    line = [(CX - wide, corner), (CX - wide * 0.45, y + 0.4), (CX - 4 - 2 * bow, y - 0.6 - 0.3 * bow), (CX, y + 0.8 + 0.5 * bow), (CX + 4 + 2 * bow, y - 0.6 - 0.3 * bow), (CX + wide * 0.45, y + 0.4), (CX + wide, corner)]
    top = [(CX - wide, corner), (CX - wide * 0.5, y - up * 0.72), (CX - 5 - bow, y - up), (CX, y - up * (0.74 - 0.22 * bow)), (CX + 5 + bow, y - up), (CX + wide * 0.5, y - up * 0.72), (CX + wide, corner)]
    under = [(CX - wide * 0.93, corner + 0.6), (CX - wide * 0.5, y + low * 0.82), (CX, y + low), (CX + wide * 0.5, y + low * 0.82), (CX + wide * 0.93, corner + 0.6)]
    s.spot(CX, y - up - 7, 4, 6, s.shade, 0.55, 2)  # the groove under the nose
    s.spot(CX + 1, y + low + 6, wide * 0.62, 4, s.deep, 0.45, 3)
    s.path(smooth(top) + "L" + smooth(line[::-1])[1:] + "Z", fill=tint(red, 0.80, 0.74, 0.74))
    s.path(smooth(line) + "L" + smooth(under[::-1])[1:] + "Z", fill=red)
    s.spot(CX - 5, y + low * 0.48, wide * 0.34, max(1.2, low * 0.17), mix(red, "#ffe6d6", 0.55), 0.6, 2)
    creases = "".join(f"M{_f(x)} {_f(y + 2)}l{_f((x - CX) * 0.04)} {_f(low * 0.55)}" for x in (CX - 12, CX - 7, CX - 2, CX + 4, CX + 9, CX + 14))
    s.path(creases, stroke=tint(red, 0.6), width=0.5, opacity=0.4)
    s.path(smooth(line), stroke=tint(s.ink, 0.8), width=1.6)
    s.path(smooth(under), stroke=s.deep, width=0.8, opacity=0.6)
    s.path(smooth(top), stroke=s.deep, width=0.7, opacity=0.4)
    for side in (-1, 1):
        s.spot(CX + side * (wide + 2), corner + 0.5, 3, 4, s.deep, 0.5, 2)


def _tusks(sheet, size):
    """The lower canines, standing up over the upper lip."""
    s, f = sheet, sheet.face
    tall = 6 + 9 * size
    for side in (-1, 1):
        x, y = CX + side * (15.5 + 0.8 * f.s["mouth_width"]), f.mouth_y + 2.5
        s.spot(x + 1, y + 1, 5, 3.5, s.deep, 0.5, 2)
        s.path(f"M{_f(x - 3.4)} {_f(y)}Q{_f(x - 2.6 + side)} {_f(y - tall * 0.6)} {_f(x + side * 2.2)} {_f(y - tall)}Q{_f(x + 3.4 + side)} {_f(y - tall * 0.5)} {_f(x + 3.4)} {_f(y)}Q{_f(x)} {_f(y + 2.4)} {_f(x - 3.4)} {_f(y)}Z",
               fill="#e2d6b6", stroke=s.ink, width=1)
        s.path(f"M{_f(x - 1)} {_f(y - 2)}Q{_f(x - 0.8 + side)} {_f(y - tall * 0.5)} {_f(x + side * 1.6)} {_f(y - tall * 0.8)}", stroke="#fbf5e2", width=1.1, opacity=0.8)


def _age_lines(sheet):
    s, f, age = sheet, sheet.face, sheet.face.age
    strong = max(0.0, (age - 0.18) / 0.82)
    nose = 13 + 2.2 * f.s["nose_width"] + f.types["nose"].get("wide", 0)
    for side in (-1, 1):
        fold = smooth([(CX + side * (nose + 2), f.nose_y - 5), (CX + side * (nose + 13), f.nose_y + 10), (CX + side * (nose + 17), f.mouth_y + 2 + 8 * strong)])
        s.path(fold, stroke=s.deep, width=5, opacity=min(0.6, 0.12 + 0.45 * strong + 0.15 * f.plump), blur=3)
        if strong:
            s.path(fold, stroke=s.ink, width=1.1, opacity=0.15 + 0.5 * strong)
            for k in range(3):  # crow's feet
                y = f.eye_y - 4 + 5 * k
                s.path(f"M{_f(CX + side * 51)} {_f(y)}q{_f(side * 5)} {_f((k - 1) * 2)} {_f(side * (8 + 3 * strong))} {_f((k - 1) * 5)}",
                       stroke=s.deep, width=0.9, opacity=0.65 * strong)
    if strong > 0.1:
        for k in range(3):
            y = f.brow_y - 17 - k * 10
            w = 34 - 5 * k
            s.path(smooth([(CX - w, y + 2 + s.wobble(1)), (CX - w * 0.4, y - 1 + s.wobble(1)), (CX + w * 0.3, y + s.wobble(1)), (CX + w, y + 3 + s.wobble(1))]),
                   stroke=s.deep, width=1.1, opacity=0.65 * strong)
        for side in (-1, 1):
            s.path(f"M{_f(CX + side * 5)} {_f(f.brow_y + 4)}q{_f(-side * 1.5)} -6 {_f(side * 0.5)} -12", stroke=s.deep, width=1, opacity=0.6 * strong)
    if strong > 0.55:
        for side in (-1, 1):
            s.path(smooth([(CX + side * 30, f.mouth_y + 8), (CX + side * 33, f.mouth_y + 18), (CX + side * 31, f.chin - 12)]), stroke=s.deep, width=1.1,
                   opacity=0.7 * strong)
            for k in range(3):
                s.path(f"M{_f(CX + side * (5 + 5 * k))} {_f(f.mouth_y - 10)}l{_f(side * 0.8)} 6", stroke=s.deep, width=0.7, opacity=0.5 * strong)
        for _k in range(9):
            s.spot(CX + s.wobble(58), f.brow_y - 12 - s.rng.random() * 40 if s.rng.random() < 0.6 else f.eye_y + 30 + s.rng.random() * 20, 1.8, 1.4,
                   s.deep, 0.35, 1)


def _beard(sheet, style, colours):
    if not style:
        return
    s, f, rng = sheet, sheet.face, sheet.rng
    y, jaw, chin = f.mouth_y, f.jaw_x, f.chin
    if style == "stubble":
        s.group("head")
        region = [(CX + x, b) for x, b in ((f.cheek * 0.97, f.nose_y + 2), (jaw * 0.78, y - 8), (33, y - 16), (12, f.nose_y + 5))]
        shape = region + mirror(region)[::-1] + [(CX - jaw - 6, f.jaw_y), (CX - f.chin_x, chin + 6), (CX + f.chin_x, chin + 6), (CX + jaw + 6, f.jaw_y)]
        s.path(smooth(shape, True), fill=colours["dark"], opacity=0.20, blur=5)
        dots = {}
        for _k in range(620):
            x, b = CX + s.wobble(jaw + 8), f.nose_y + 4 + rng.random() * (chin - f.nose_y)
            if abs(x - CX) < 30 and y - 6 < b < y + 9 or b < y - 16 and abs(x - CX) < jaw * 0.80 and not (abs(x - CX) < 22 and b > f.nose_y + 5):
                continue
            colour = colours["silver"] if rng.random() < colours["grey"] else colours["dark"]
            dots.setdefault(colour, []).append(f"M{_f(x)} {_f(b)}l{_f(s.wobble(0.6))} 1.4")
        for colour, parts in dots.items():
            s.path("".join(parts), stroke=colour, width=0.7, opacity=0.55)
        s.end()
        return
    if style == "sideburns":
        half = [[(f.edge(f.eye_y + 8) + 1, f.eye_y + 8), (f.cheek + 1, f.nose_y), (jaw + 3, f.jaw_y - 2), (jaw * 0.86, f.jaw_y + 13)],
                [(f.edge(f.eye_y + 8) - 9, f.eye_y + 10), (f.cheek - 17, f.nose_y + 4), (jaw - 22, f.jaw_y - 6), (jaw * 0.60, f.jaw_y + 8)]]
        _both(s, [[(CX + a, b) for a, b in guide] for guide in half], 130, colours, width=1.0, loose=2.2, fill=False, ends=0.4, opacity=0.85)
        return
    long_ = {"short": 5, "full": 24, "long": 92, "goatee": 18, "moustache": 0, "pointed": 40, "braided": 34, "braids": 30, "forked": 30}[style]
    if style not in ("goatee", "moustache"):
        bottom = chin + long_
        half = [
            [(f.edge(f.eye_y + 18) + 1, f.eye_y + 18), (f.cheek + 2, f.nose_y + 2), (jaw + 4 + long_ * 0.10, f.jaw_y + 12), (f.chin_x + 10 + long_ * 0.06, bottom - 5)],
            [(f.edge(f.eye_y + 18) - 7, f.eye_y + 22), (f.cheek - 10, f.nose_y + 10), (jaw - 6, f.jaw_y + 12), (f.chin_x + 2, bottom)],
            [(f.cheek - 17, f.nose_y + 4), (jaw - 12, y + 4), (f.chin_x + 10, chin - 8), (f.chin_x * 0.65, bottom + 2)],
            [(33, y - 7), (33, y + 8), (21, chin - 8), (f.chin_x * 0.35, bottom + 4)],
            [(12, y + 14), (12, y + 20), (9, chin - 4), (5, bottom + 5)],
            [(-1, y + 12), (-1, y + 20), (-1, chin - 4), (-1, bottom + 6)]]
        if style == "pointed":  # the tips drawn together
            half = [guide[:-1] + [(guide[-1][0] * 0.25, guide[-1][1] - 14 * k / 5 + 8)] for k, guide in enumerate(half[::-1])][::-1]
        right = [[(CX + a, b) for a, b in guide] for guide in half]
        both = right[:5] + [mirror(g) for g in right[4::-1]]
        s.path(smooth([g[0] for g in both[:4]] + [(CX + 14, y + 13), (CX - 14, y + 13)] + [g[0] for g in both[6:]]
                      + both[-1][1:] + [g[-1] for g in both[1:-1]][::-1] + both[0][1:][::-1], True), fill=colours["dark"], opacity=0.8, blur=2)
        _strands(s, right, 230 if long_ > 10 else 260, colours, width=1.0, loose=2.4 if long_ > 10 else 1.2, fill=False, ends=0.45, opacity=0.85)
        _strands(s, [mirror(g) for g in right], 230 if long_ > 10 else 260, colours, width=1.0, loose=2.4 if long_ > 10 else 1.2, fill=False, ends=0.45, opacity=0.85)
        s.spot(CX, y + 13, 9, 3, colours["dark"], 0.7, 2)
        metal = "#c79d3d" if s.looks["clothes"]["wealth"] >= 2 else "#96683a"
        if style == "braided":
            _braid(s, colours, CX, bottom - 8, bottom + 52, size=15)
        elif style == "braids":
            for side in (-1, 1):
                _braid(s, colours, CX + side * 19, bottom - 8, bottom + 44, size=10)
        elif style == "forked":  # two tails, each held by a ring
            for side in (-1, 1):
                tail = [[(CX + side * 2, bottom - 16), (CX + side * 8, bottom + 22), (CX + side * 15, bottom + 62)], [(CX + side * 33, bottom - 18), (CX + side * 27, bottom + 20), (CX + side * 19, bottom + 64)]]
                _strands(s, tail, 60, colours, loose=1.6, ends=0.12)
                a, b = _along(tail[0], 0.6)
                c, d = _along(tail[1], 0.6)
                for colour, width in ((tint(metal, 0.3), 9), (metal, 6.5)):
                    s.path(f"M{_f(a)} {_f(b)}L{_f(c)} {_f(d)}", stroke=colour, width=width)
                s.path(f"M{_f(a)} {_f(b - 1.5)}L{_f((a + c) / 2)} {_f((b + d) / 2 - 1.5)}", stroke=mix(metal, "#ffffff", 0.5), width=1.2)
    elif style == "goatee":
        right = [[(CX + 25, y + 4), (CX + 23, chin - 12), (CX + 12, chin + long_ - 6)], [(CX + 8, y + 14), (CX + 8, chin - 8), (CX + 2, chin + long_)]]
        s.path(smooth(right[0] + mirror(right[0])[::-1] + [(CX - 10, y + 14), (CX + 10, y + 14)], True), fill=colours["dark"], opacity=0.75, blur=2)
        _both(s, right, 80, colours, fill=False, ends=0.3, loose=1.5)
    # The moustache
    drop = {"moustache": 8, "goatee": 8, "short": 6, "full": 12, "long": 16}.get(style, 15)
    guides = [[(CX + 1, f.nose_y + 5), (CX + 13, f.nose_y + 7), (CX + 27, y - 3), (CX + 33, y + drop)],
              [(CX + 1, y - 5), (CX + 12, y - 2.5), (CX + 23, y + 1), (CX + 29, y + drop + 2)]]
    s.path(smooth(guides[0] + guides[1][::-1], True) + smooth(mirror(guides[0]) + mirror(guides[1])[::-1], True), fill=colours["dark"], opacity=0.75, blur=1)
    _both(s, guides, 75, colours, fill=False, loose=0.9, ends=0.25)


# --- Below the head ----------------------------------------------------------------------------

def _neck(sheet):
    s, f = sheet, sheet.face
    n, base = f.neck, f.neck_y
    right = [(CX + x, y) for x, y in f.neck_side]
    d = smooth(right) + "L" + smooth(mirror(right)[::-1])[1:] + "Z"
    s.clip("neck", d)
    s.path(d, fill=mix(s.skin, s.shade, 0.22))
    s.group("neck")
    s.path(smooth([(CX - n, f.chin - 40), (CX - n + 2, f.chin - 4), (CX - 12, f.chin + 26 + 4 * f.plump), (CX + 18, f.chin + 34), (CX + n + 6, f.chin + 46),
                   (CX + n + 12, f.chin - 40)], True), fill=s.deep, opacity=0.75, blur=5)
    s.path(smooth([(CX + n * 0.5, f.chin), (CX + n * 0.72, base - 20), (CX + n + 8, base - 4), (CX + n + 30, base - 12), (CX + n + 20, f.chin - 20)], True),
           fill=s.deep, opacity=0.45, blur=7)
    for side in (-1, 1):  # the tendons and collarbones
        s.path(smooth([(CX + side * n * 0.86, f.chin + 8), (CX + side * n * 0.48, base - 14), (CX + side * 8, base + 12)]), stroke=s.deep, width=3,
               opacity=0.28 + 0.2 * f.gaunt + 0.15 * f.age, blur=2)
        s.path(smooth([(CX + side * 9, base + 15), (CX + side * 40, base + 13), (CX + side * 78, base + 6)]), stroke=s.deep, width=3.5,
               opacity=0.42 - 0.2 * f.plump, blur=2)
        s.path(smooth([(CX + side * 11, base + 12), (CX + side * 40, base + 9), (CX + side * 74, base + 2)]), stroke=s.light, width=2.5, opacity=0.4, blur=2)
    s.spot(CX, base + 14, 6, 7, s.deep, 0.45, 3)
    if f.bust:
        for side in (-1, 1):
            s.spot(CX + side * 27, base + 74, 22, 17, s.light, 0.35 * f.bust, 7)
            s.path(smooth([(CX + side * 13, base + 64), (CX + side * 4, base + 80), (CX + side * 3, base + 112)]), stroke=s.deep, width=5, opacity=0.28 * f.bust, blur=3)
        s.path(smooth([(CX, base + 70), (CX + 0.5, base + 86), (CX, base + 112)]), stroke=s.deep, width=2.6, opacity=0.55 * f.bust, blur=1)
    if f.male:
        s.spot(CX + 3, f.chin + 34, 5, 7, s.deep, 0.35, 3)
        s.spot(CX - 3, f.chin + 31, 4, 5, s.light, 0.35, 3)
    if f.plump > 0.3:  # the double chin
        s.path(smooth([(CX - n * 0.8, f.chin + 2), (CX - 10, f.chin + 15), (CX + 14, f.chin + 15), (CX + n * 0.8, f.chin + 2)]), stroke=s.ink, width=1.6,
               opacity=0.5 * f.plump)
    if f.age > 0.5:
        for k in range(2):
            y = f.chin + 28 + 14 * k
            s.path(smooth([(CX - n * 0.7, y), (CX, y + 5), (CX + n * 0.7, y - 1)]), stroke=s.deep, width=1, opacity=0.5 * f.age)
    s.end()
    s.path(smooth(right[:5]), stroke=s.ink, width=1.1, opacity=0.8)
    s.path(smooth(mirror(right[:5])), stroke=s.ink, width=1.1, opacity=0.6)


BASIC = ("smock", "band_tunic", "laced_shirt", "vest", "shawl", "kirtle", "low_gown", "fur")
LINEN = ("#cfc4a8", "#d9cfb8", "#ece5d3", "#f0eadb")  # by wealth


def _bust(s, name, colour, top=0):
    """Light and shade on the cloth over the bust. name: the clip."""
    f, base = s.face, s.face.neck_y + top
    s.group(name)
    for side in (-1, 1):
        wide = f.shoulder * 0.60
        s.path(smooth([(CX + side * (f.neck + 20), base + 34), (CX + side * 50, base + 66), (CX + side * 42, base + 96)]), stroke=mix(colour, "#fff3da", 0.28), width=26,
               opacity=(0.40 if side < 0 else 0.24) * f.bust, blur=9)
        edge = [(CX + side * (wide - 3), base + 62), (CX + side * (wide + 2), base + 92), (CX + side * (wide - 9), base + 118), (CX + side * (wide - 34), HEIGHT + 12)]
        s.path(smooth(edge), stroke=tint(colour, 0.38), width=10, opacity=0.50 * f.bust, blur=5)
        s.path(smooth(edge), stroke=tint(colour, 0.28), width=1.1, opacity=0.40 * f.bust)
    s.path(smooth([(CX, base + 78), (CX, base + 104), (CX, HEIGHT + 4)]), stroke=tint(colour, 0.40), width=12, opacity=0.48 * f.bust, blur=5)
    s.end()


def _weave(s, garment, name="cloth"):
    """Stripes, checks and patches of a garment."""
    colour, second, pattern = garment["colour"], garment["second"], garment.get("pattern")
    thread = mix(colour, second, 0.75) if pattern else ""
    s.group(name)
    if pattern in ("stripes", "checks"):
        s.path("".join(f"M{CX + 15 * k} 290Q{CX + 17 * k} 390 {CX + 18 * k} {HEIGHT}" for k in range(-13, 14)), stroke=thread, width=3.4, opacity=0.5)
    if pattern == "checks":
        s.path("".join(f"M0 {300 + 17 * k}Q{CX} {322 + 17 * k} {WIDTH} {300 + 17 * k}" for k in range(12)), stroke=thread, width=3.4, opacity=0.42)
    if garment.get("patch"):
        side = garment["patch"]
        x, y = CX + side * s.face.shoulder * 0.60, s.face.neck_y + 66
        patch = [(x - 13, y - 11), (x + 12, y - 14), (x + 14, y + 12), (x - 11, y + 14)]
        d = "M" + "L".join(f"{_f(a)} {_f(b)}" for a, b in patch) + "Z"
        s.path(d, fill=mix(second, colour, 0.35), stroke=tint(colour, 0.4), width=1)
        s.path(d, stroke=mix(second, "#e8dcc0", 0.5), width=1.5, extra=' stroke-dasharray="2.5 4"')
    s.end()


def _kerchief(s, colour):
    """A cloth knotted round the neck."""
    f = s.face
    n, base = f.neck, f.neck_y
    for side in (-1, 1):
        tail = [(CX, base + 14), (CX + side * 12, base + 24), (CX + side * 19, base + 48), (CX + side * 5, base + 42)]
        _cloth(s, smooth(tail, True), tint(colour, 0.9), f"tail{'r' if side > 0 else 'l'}", rough=False)
    ring = [(n + 12, base - 15), (n * 0.75, base + 12), (0, base + 23), (0, base + 6), (n * 0.7, base - 4), (n + 4, base - 27)]
    right = [(CX + x, y) for x, y in ring]
    _cloth(s, smooth(mirror(right[:3]) + right[:2][::-1]) + "L" + smooth(right[3:][::-1] + mirror(right[4:]))[1:] + "Z", colour, "kerchief", rough=False,
           folds=_folds(s, [(n * 0.8, base - 4), (n * 0.4, base + 9), (4, base + 14)]))
    s.add(f'<ellipse cx="{CX}" cy="{_f(base + 16)}" rx="7.5" ry="7" fill="{colour}" stroke="{tint(colour, 0.3)}" stroke-width="1.2"/>')


def _basic_clothes(s, garment, items, hang):
    """Everyday clothes, the fur collar and the gown with a low neckline."""
    f = s.face
    style, colour, second, wealth = garment["style"], garment["colour"], garment["second"], garment["wealth"]
    base, n, out = f.neck_y, f.neck, f.shoulder
    linen, low = LINEN[wealth], bool(garment.get("low") and f.bust)
    if style == "smock":  # gathered at the neckband
        right, d = _body(s, 6, 16)
        _cloth(s, d, colour, "cloth", folds=hang)
        _weave(s, garment)
        if f.bust:
            _bust(s, "cloth", colour)
        band = mirror(right[:4])[::-1][:-1] + right[:4]
        gathers = []
        for k in range(1, 22):
            x, y = _along(band, k / 22)
            lean = (x - CX) * 0.16
            gathers.append(f"M{_f(x)} {_f(y + 3)}q{_f(lean * 0.4)} 12 {_f(lean)} {_f(22 + 8 * s.rng.random())}")
        s.path("".join(gathers), stroke=tint(colour, 0.4), width=1.3, opacity=0.6)
        s.path(smooth(band), stroke=tint(colour, 0.35), width=8)
        s.path(smooth(band), stroke=mix(colour, "#fff3da", 0.22), width=6)
        y = right[0][1]
        for side in (-1, 1):  # the drawstring
            s.path(f"M{CX} {_f(y)}q{side * 13} -5 {side * 12} 5q{side * -2} 7 {side * -12} -4M{CX} {_f(y + 1)}q{side * 4} 10 {side * 7} 22", stroke=tint(second, 0.45), width=2.6)
            s.path(f"M{CX} {_f(y)}q{side * 13} -5 {side * 12} 5q{side * -2} 7 {side * -12} -4M{CX} {_f(y + 1)}q{side * 4} 10 {side * 7} 22", stroke=mix(second, "#e8dcc0", 0.3), width=1.4)
    elif style == "band_tunic":  # a wide border round the neck and a slit
        right, d = _body(s, 5, 14)
        _cloth(s, d, colour, "cloth", folds=hang)
        _weave(s, garment)
        if f.bust:
            _bust(s, "cloth", colour)
        slit = f"M{CX - 8} {_f(base + 20)}L{CX} {_f(base + 50)}L{CX + 8} {_f(base + 20)}Z"
        s.path(slit, stroke=tint(second, 0.3), width=16)
        s.path(slit, fill=mix(s.skin, s.shade, 0.6), stroke=second, width=13.5)
        s.path(f"M{CX - 5} {_f(base + 14)}L{CX} {_f(base + 42)}L{CX + 5} {_f(base + 14)}Z", fill=mix(s.skin, s.shade, 0.7), stroke=tint(second, 0.35), width=1.2)
        band = [(x, y + 3) for x, y in mirror(right[:4])[::-1][:-1] + right[:4]]
        s.path(smooth(band), stroke=tint(second, 0.3), width=14)
        s.path(smooth(band), stroke=second, width=11.5)
        s.path(smooth(band), stroke=mix(second, "#fff0c0", 0.5), width=2.2, opacity=0.8, extra=' stroke-dasharray="2 5"')
        s.path(smooth([(x, y - 5) for x, y in band]), stroke=tint(second, 0.5), width=1, opacity=0.7)
    elif style == "laced_shirt":  # linen, open at the throat, with a soft collar
        deep = 60 if f.male else 66 if low else 40
        _right, d = _body(s, 4, 14)
        shirt = mix(linen, colour, 0.22)
        _cloth(s, d, shirt, "cloth", folds=hang)
        _weave(s, {**garment, "colour": shirt})
        if f.bust:
            _bust(s, "cloth", shirt)
        gap = [(CX - n * 0.62, base - 4), (CX - 13, base + 22), (CX, base + deep), (CX + 13, base + 22), (CX + n * 0.62, base - 4)]
        d = "M" + "L".join(f"{_f(x)} {_f(y)}" for x, y in gap) + "Z"
        s.clip("gap", d)
        s.group("gap")
        s.spot(CX, base + 46, 30, 30, mix(s.skin, s.shade, 0.22), 1, 5)
        s.spot(CX, base + 14, 6, 7, s.deep, 0.4, 3)
        s.path(f"M{CX} {_f(base + 30)}V{_f(base + deep)}", stroke=s.deep, width=3, opacity=0.4, blur=2)
        s.end()
        s.path("M" + "L".join(f"{_f(x)} {_f(y)}" for x, y in gap), stroke=tint(shirt, 0.35), width=1.6)
        for k in range(int((deep - 22) / 11)):
            y, w = base + 24 + 11 * k, 12 * (1 - 11 * k / (deep - 16)) + 2
            s.path(f"M{_f(CX - w)} {_f(y)}L{_f(CX + w - 1)} {_f(y + 10)}M{_f(CX + w)} {_f(y)}L{_f(CX - w + 1)} {_f(y + 10)}", stroke="#5a3a26", width=1.7)
        for side, name in ((1, "flapr"), (-1, "flapl")):
            flap = [(CX + side * x, y) for x, y in ((n + 8, base - 24), (n * 0.62, base - 5), (12, base + 20), (n * 0.62, base + 31), (n + 14, base + 14), (n + 20, base - 8))]
            _cloth(s, "M" + "L".join(f"{_f(x)} {_f(y)}" for x, y in flap) + "Z", mix(shirt, "#ffffff", 0.12), name, rough=False)
    elif style == "vest":  # buttoned over a shirt
        right, d = _body(s, 4, 10)
        _cloth(s, d, linen, "shirt", folds=hang[4:])
        s.path(smooth(mirror(right[:4])[::-1][:-1] + right[:4]), stroke=tint(linen, 0.75), width=5)
        s.path(f"M{CX} {_f(base + 10)}V{_f(base + 60)}", stroke=tint(linen, 0.6), width=1.2)
        half = [(0, base + 56), (14, base + 34), (n + 10, base + 4), (n + 22, base - 5), (n + 46, base + 6), (out * 0.74, base + 26), (out * 0.68, base + 66), (out * 0.72, HEIGHT + 10)]
        edge = [(CX + x, y) for x, y in half]
        _cloth(s, smooth(mirror(edge)[::-1][:-1] + edge) + "Z", colour, "vest", rough=wealth < 2, folds=_folds(s, [(n + 24, base + 34), (n + 22, base + 80), (n + 24, HEIGHT)]))
        _weave(s, {**garment, "patch": 0}, "vest")
        if f.bust:
            _bust(s, "vest", colour)
        s.path(smooth([(x, y + 4) for x, y in mirror(edge[:4])[::-1][:-1] + edge[:4]]), stroke=mix(second, colour, 0.3), width=2.6)
        s.path(f"M{CX} {_f(base + 56)}V{HEIGHT}", stroke=tint(colour, 0.25), width=1.6)
        for k in range(4):
            s.add(f'<circle cx="{CX + 6}" cy="{_f(base + 68 + 18 * k)}" r="3.4" fill="{second}" stroke="{tint(second, 0.35)}" stroke-width="0.9"/>')
    elif style == "shawl":
        _right, d = _body(s, 8, 24)
        dress = mix(colour, linen, 0.25)
        _cloth(s, d, dress, "cloth", folds=hang[2:4])
        s.path(smooth(mirror(_right[:4])[::-1][:-1] + _right[:4]), stroke=linen, width=4)
        livery, s.under = s.under, None  # the town's colours go over the shawl
        draw_necklaces(s, items, n + 10, base - 20)
        for side, name in ((-1, "shawll"), (1, "shawlr")):
            inner = [(n + 9, base - 21), (n * 0.85, base + 22), (12, base + 66), (-30, HEIGHT + 10)]
            outer = [(out + 8, HEIGHT + 10), (out + 10, base + 80), (out * 0.98, base + 42), (out * 0.80, base + 18), (n + 40, base - 1), (n + 18, base - 18)]
            d = smooth([(CX + side * x, y) for x, y in inner]) + "L" + smooth([(CX + side * x, y) for x, y in outer])[1:] + "Z"
            _cloth(s, d, second, name, folds=[[(CX + side * x, y) for x, y in row] for row in (
                ((n + 24, base - 4), (n + 14, base + 40), (24, HEIGHT)), ((n + 54, base + 10), (n + 44, base + 60), (n + 26, HEIGHT)), ((out * 0.86, base + 40), (out * 0.78, base + 84), (out * 0.66, HEIGHT)))])
            s.group(name)
            s.path("".join(f"M{_f(CX + side * (20 + 11 * k))} {_f(base - 24)}l{side * -70} 170" for k in range(22)), stroke=mix(second, "#fff0d0", 0.4), width=1, opacity=0.35)
            s.end()
            s.path(smooth([(CX + side * (x + 5), y + 2) for x, y in inner]), stroke=mix(second, "#fff0d0", 0.45), width=2.2, opacity=0.8, extra=' stroke-dasharray="1.5 4"')
        if livery:
            livery()
    elif style == "kirtle":  # a laced bodice over a linen shift
        dip = 68 if low else 30
        right, d = _body(s, 30 if low else 22, dip, bare=True)
        _cloth(s, d, linen, "shift", folds=hang[4:])
        band = mirror(right[:3])[::-1][:-1] + right[:3]
        gathers = "".join(f"M{_f(x)} {_f(y + 2)}l{_f((x - CX) * 0.05)} {_f(9 + 5 * s.rng.random())}" for x, y in (_along(band, k / 26) for k in range(1, 26)))
        s.path(gathers, stroke=tint(linen, 0.5), width=1.1, opacity=0.6)
        s.path(smooth(band), stroke=tint(linen, 0.6), width=4.6)
        s.path(smooth(band), stroke=mix(linen, "#ffffff", 0.4), width=3)
        top = base + max(dip + 12, 56)
        half = [(0, top + 2), (34, top - 2), (n + 24, top - 12), (n + 34, base + 34), (n + 38, base + 3), (n + 62, base + 13), (out * 0.76, base + 44), (out * 0.70, base + 84), (out * 0.66, HEIGHT + 10)]
        edge = [(CX + x, y) for x, y in half]
        _cloth(s, smooth(mirror(edge)[::-1][:-1] + edge) + "Z", colour, "bodice", rough=wealth < 2, folds=_folds(s, [(n + 48, base + 16), (n + 42, base + 60), (n + 24, HEIGHT)]))
        _weave(s, {**garment, "patch": 0}, "bodice")
        if f.bust:
            _bust(s, "bodice", colour)
        s.path(smooth([(x, y + 3) for x, y in mirror(edge[:4])[::-1][:-1] + edge[:4]]), stroke=second, width=2.6)
        for side in (-1, 1):
            s.path(f"M{CX + side * 9} {_f(top + 4)}V{HEIGHT}", stroke=tint(colour, 0.4), width=1.4)
        for k in range(7):
            y = top + 8 + 11 * k
            s.path(f"M{CX - 8} {_f(y)}L{CX + 8} {_f(y + 9)}M{CX + 8} {_f(y)}L{CX - 8} {_f(y + 9)}", stroke=tint(second, 0.35), width=2.8)
            s.path(f"M{CX - 8} {_f(y)}L{CX + 8} {_f(y + 9)}M{CX + 8} {_f(y)}L{CX - 8} {_f(y + 9)}", stroke=mix(second, "#e8dcc0", 0.5), width=1.5)
    elif style == "low_gown":  # a wide, low neckline with a fitted bodice
        right, d = _body(s, 46, 84 if low else 46, bare=True)
        _cloth(s, d, colour, "cloth", rough=wealth < 2, folds=hang[4:])
        if f.bust:
            _bust(s, "cloth", colour, 8)
        band = mirror(right[:3])[::-1][:-1] + right[:3]
        for side in (-1, 1):  # seams of the bodice and the sleeves
            s.path(smooth([(CX + side * 52, base + 78), (CX + side * 56, base + 100), (CX + side * 42, HEIGHT)]), stroke=tint(colour, 0.35), width=1.3, opacity=0.7)
            s.path(smooth([(CX + side * out * 0.80, base + 20), (CX + side * out * 0.74, base + 54), (CX + side * out * 0.70, base + 92)]), stroke=tint(colour, 0.3), width=1.6, opacity=0.8)
        s.path(smooth(band), stroke=tint(second, 0.35), width=8.4)
        s.path(smooth(band), stroke=second, width=6.4)
        s.path(smooth(band), stroke=mix(second, "#fff0c0", 0.55), width=1.8, opacity=0.9, extra=' stroke-dasharray="1.5 4"')
    elif style == "fur":  # a broad fur collar over a tunic
        _right, d = _body(s, 5, 22)
        _cloth(s, d, colour, "cloth", folds=hang)
        _weave(s, garment)
        if f.bust:
            _bust(s, "cloth", colour)
        draw_necklaces(s, items, n + 20, base - 10, 44)
        fur = garment.get("fur") or "#5d4630"
        low_, rim = [(0, base + 58), (n + 6, base + 50), (n + 54, base + 34), (n + 70, base + 16), (n + 40, base - 8), (n + 12, base - 30)], [(0, base + 14), (n * 0.62, base + 5), (n + 4, base - 22)]
        right, edge = [(CX + x, y) for x, y in low_], [(CX + x, y) for x, y in rim]
        outer, inner = mirror(right)[::-1][:-1] + right, mirror(edge)[::-1][:-1] + edge
        s.path(smooth(outer) + "L" + smooth(inner[::-1])[1:] + "Z", fill=tint(fur, 0.55))
        hairs = {}
        for k in range(760):
            share, deep = s.rng.random(), s.rng.random()
            (a, b), (c, d) = _along(inner, share), _along(outer, share)
            x, y, long = a + (c - a) * deep, b + (d - b) * deep, 7 + 6 * s.rng.random()
            way = math.atan2(d - b + 14, c - a) + s.wobble(0.35)
            tone = s.rng.random() - (x - CX) / 420
            shade = tint(fur, 0.6) if tone < 0.25 else fur if tone < 0.65 else mix(fur, "#e9dcc0", 0.35)
            hairs.setdefault(shade, []).append(f"M{_f(x)} {_f(y)}q{_f(math.cos(way) * long * 0.5 + s.wobble(1.5))} {_f(math.sin(way) * long * 0.5)} {_f(math.cos(way) * long)} {_f(math.sin(way) * long)}")
        for shade, lines in hairs.items():
            s.path("".join(lines), stroke=shade, width=1.5, opacity=0.9)
    if garment.get("kerchief"):
        _kerchief(s, garment["kerchief"])


# Office regalia whose bands rise beside the neck: necklaces go under them,
# or their ends would lie on the bands instead of going round the neck.
OVER_NECKLACES = ("stole",)


def draw_necklaces(s, items, reach, top, lower=0):
    """The necklaces, and before them, once, the town's tabard and the straps
    of slung weapons (a stole after them)."""
    office = ((s.looks.get("livery") or {}).get("office") or {}).get("kind")
    if office in OVER_NECKLACES and s.under:
        _draw_necklaces(s, items, reach, top, lower)
        _under(s)
        _straps(s)
        return
    _under(s)
    _straps(s)
    _draw_necklaces(s, items, reach, top, lower)


def _straps(s):
    if not s.straps:
        s.straps = True
        _gear_front(s, s.looks.get("slung"), s.looks.get("quiver"))


def _clothes(sheet, garment, items=()):
    """The garment, and the necklaces among the items at the right layer: under
    a standing collar, a hood on the shoulders and a cloak."""
    s, f = sheet, sheet.face
    style, colour, second = garment["style"], garment["colour"], garment["second"]
    base, n = f.neck_y, f.neck
    hang = _folds(s, [(n + 30, base + 22), (n + 42, base + 60), (n + 38, HEIGHT)], [(26, base + 40), (32, base + 80), (28, HEIGHT)],
                  [(f.shoulder - 14, base + 46), (f.shoulder - 22, base + 80), (f.shoulder - 20, HEIGHT)])
    if f.bust:  # the cloth falls from the shoulder to the bust and in beside the arm
        hang = _folds(s, [(n + 36, base + 24), (n + 38, base + 48), (n + 32, base + 72)], [(44, base + 104), (38, base + 118), (33, HEIGHT + 4)],
                      [(f.shoulder * 0.74, base + 50), (f.shoulder * 0.73, base + 88), (f.shoulder * 0.64, HEIGHT)])
    if style in BASIC:
        _basic_clothes(s, garment, items, hang)
    elif style == "tunic":
        right, d = _body(s, 5, 22)
        _cloth(s, d, colour, "cloth", folds=hang)
        _weave(s, garment)
        slit = f"M{CX - 5} {_f(base + 20)}L{CX} {_f(base + 56)}L{CX + 5} {_f(base + 20)}Z"
        s.path(slit, fill=s.shade, stroke=tint(colour, 0.25), width=1.2)
        for k in range(3):
            y = base + 27 + 9 * k
            s.path(f"M{_f(CX - 6 + k)} {_f(y)}L{_f(CX + 5 - k)} {_f(y + 6)}M{_f(CX + 6 - k)} {_f(y)}L{_f(CX - 5 + k)} {_f(y + 6)}", stroke=mix(second, "#e8dcc0", 0.4), width=1.4)
        for points in (right[:4], mirror(right[:4])):
            s.path(smooth(points), stroke=second, width=5)
            s.path(smooth(points), stroke=tint(second, 0.35), width=1, opacity=0.7)
    elif style == "shirt":  # an open shirt under a jerkin
        _right, d = _body(s, 3, 34)
        _cloth(s, d, "#d9cfb8" if garment["wealth"] < 2 else "#ece5d3", "shirt", folds=hang[2:4])
        out = f.over_shoulder(wide=1, thick=6.5)[::-1]
        edge = [out[-1], (n + 7, base + 10), (33, base + 62), (20, HEIGHT + 10)]
        for side, name in ((1, "jerkinr"), (-1, "jerkinl")):
            d = smooth([(CX + side * x, y) for x, y in edge]) + "L" + smooth([(CX + side * x, y) for x, y in out])[1:] + "Z"
            _cloth(s, d, colour, name, rough=False, folds=[[(CX + side * x, y) for x, y in [(f.shoulder - 24, base + 34), (f.shoulder - 34, base + 70), (f.shoulder - 30, HEIGHT)]]])
            s.path(smooth([(CX + side * (x + 5), y + 2) for x, y in edge]), stroke=tint(colour, 0.35), width=1, opacity=0.8, extra=' stroke-dasharray="4 3"')
    elif style == "doublet":
        right, d = _body(s, 4, 6, wide=4)
        _cloth(s, d, colour, "cloth", rough=False, folds=hang[:2] + hang[4:])
        s.path(f"M{CX} {_f(base + 4)}V{HEIGHT}", stroke=tint(colour, 0.25), width=1.6)
        for k in range(6):
            y = base + 16 + 17 * k
            s.add(f'<circle cx="{CX + 6}" cy="{_f(y)}" r="3.2" fill="{second}" stroke="{tint(second, 0.35)}" stroke-width="0.9"/>'
                  f'<circle cx="{CX + 5}" cy="{_f(y - 1)}" r="1" fill="#fff4d0" opacity="0.8"/>')
        draw_necklaces(s, items, n + 17, base - 12, 14)  # its ends lie under the collar
        collar = [(CX - n - 19, base - 8), (CX - n - 6, base - 33), (CX - n * 0.5, base - 17), (CX, base - 10), (CX + n * 0.5, base - 17), (CX + n + 6, base - 33),
                  (CX + n + 19, base - 8), (CX + n * 0.5, base + 5), (CX, base + 9), (CX - n * 0.5, base + 5)]
        _cloth(s, smooth(collar, True), tint(colour, 0.85), "collar", rough=False)
        s.path(smooth(collar[1:6]), stroke="#ece5d3", width=3.5)
        for side in (-1, 1):
            for k in range(3):
                s.path(smooth([(CX + side * (24 + 22 * k), base + 24 + 4 * k), (CX + side * (22 + 20 * k), base + 70), (CX + side * (18 + 18 * k), HEIGHT)]),
                       stroke=second, width=1.6, opacity=0.55)
    elif style == "gown":
        _right, d = _body(s, 34, 46, bare=True)
        _cloth(s, d, colour, "cloth", rough=garment["wealth"] < 2, folds=hang[4:] + _folds(s, [(22, base + 66), (30, base + 90), (26, HEIGHT)]))
        edge = _right[:3]
        s.path(smooth(mirror(edge)[::-1][:-1] + edge), stroke="#e9e0cb", width=6)
        s.path(smooth(mirror(edge)[::-1][:-1] + edge), stroke=second, width=2.4)
    elif style == "robe":
        _right, d = _body(s, 8, 48)
        _cloth(s, d, colour, "cloth", rough=False, folds=hang)
        for side in (-1, 1):
            edge = [(CX + side * (n + 9), base - 13), (CX + side * (n * 0.66), base + 26), (CX + side * 5, base + 62), (CX - side * 6, HEIGHT)]
            s.path(smooth(edge), stroke=tint(second, 0.3), width=15)
            s.path(smooth(edge), stroke=second, width=12.5)
            s.path(smooth(edge), stroke=mix(second, "#fff0c0", 0.5), width=1.1, opacity=0.8, extra=' stroke-dasharray="3 5"')
    elif style == "apron":  # sleeves rolled up for work, a bib over the shirt
        right, d = _body(s, 5, 20)
        _cloth(s, d, colour, "cloth", folds=hang)
        s.path(smooth(right[:4]), stroke=tint(colour, 0.6), width=4)
        s.path(smooth(mirror(right[:4])), stroke=tint(colour, 0.6), width=4)
        bib = garment.get("apron") or "#cfc5ad"
        for side in (-1, 1):
            strap = smooth([(CX + side * (n + 20), base - 10), (CX + side * (n + 10), base + 18), (CX + side * 42, base + 54)])
            s.path(strap, stroke=tint(bib, 0.3), width=13)
            s.path(strap, stroke=tint(bib, 0.9), width=10.5)
        half = [(0, base + 49), (44, base + 46), (50, base + 72), (70, base + 96), (84, HEIGHT + 10)]
        right = [(CX + x, y) for x, y in half]
        _cloth(s, smooth(mirror(right)[::-1][:-1] + right) + "Z", bib, "bib", folds=_folds(s, [(30, base + 78), (34, HEIGHT)]))
        s.path(smooth([(x, y + 5) for x, y in mirror(right[:2])[::-1][:-1] + right[:2]]), stroke=tint(bib, 0.45), width=1, opacity=0.8, extra=' stroke-dasharray="4 3"')
    elif style == "cowl":  # a hood lying on the shoulders over a tunic
        _right, d = _body(s, 5, 22)
        _cloth(s, d, colour, "cloth", folds=hang)
        draw_necklaces(s, items, n + 24, base - 10, 42)
        low = [(0, base + 74), (n + 8, base + 62), (n + 58, base + 34), (n + 62, base + 14), (n + 34, base - 11), (n + 10, base - 33)]
        inner = [(n + 3, base - 22), (n * 0.62, base + 6), (0, base + 18)]
        right, rim = [(CX + x, y) for x, y in low], [(CX + x, y) for x, y in inner]
        _cloth(s, smooth(mirror(right)[::-1][:-1] + right) + "L" + smooth(rim + mirror(rim)[::-1][1:])[1:] + "Z", second, "cowl", folds=_folds(
            s, [(n + 16, base - 18), (n * 0.95, base + 20), (12, base + 38)], [(n + 34, base - 4), (n + 24, base + 30), (22, base + 58)]))
    elif style == "wrap":  # crossed over the chest, with embroidered edges
        _right, d = _body(s, 8, 46)
        _cloth(s, d, colour, "cloth", rough=garment["wealth"] < 2, folds=hang)
        for side, low in ((-1, [(side_x, y) for side_x, y in ((4, base + 58), (-12, base + 74))]), (1, [(2, base + 58), (-26, base + 96), (-44, HEIGHT + 10)])):
            edge = [(CX + side * x, y) for x, y in [(n + 9, base - 13), (n * 0.66, base + 24)] + low]
            s.path(smooth(edge), stroke=tint(second, 0.3), width=14)
            s.path(smooth(edge), stroke=second, width=11.5)
            for k in range(1, 9 if side > 0 else 6):
                x, y = _along(edge, k / (9 if side > 0 else 6))
                leaf(s, x, y, 4.2, mix(second, "#fff0c0", 0.45), side * (0.5 + 0.9 * (k % 2)))
    elif style == "high_collar":  # a flared collar standing open, leaf clasps down the front
        _right, d = _body(s, 6, 40)
        _cloth(s, d, colour, "cloth", rough=False, folds=hang)
        draw_necklaces(s, items, n + 6, base - 21)
        s.path(f"M{CX} {_f(base + 40)}V{HEIGHT}", stroke=tint(colour, 0.25), width=1.6)
        for k in range(3):
            for side in (-1, 1):
                leaf(s, CX, base + 64 + 26 * k, 8, second, side * math.pi / 2)
        for side, name in ((1, "wingr"), (-1, "wingl")):
            wing = [(CX + side * x, y) for x, y in ((2, base + 46), (n * 0.62, base + 18), (n + 5, base - 18), (n + 13, f.chin + 8), (n + 25, f.chin + 2), (n + 30, base - 26),
                                                  (n + 27, base - 4), (n * 0.95, base + 30))]
            _cloth(s, smooth(wing, True), tint(colour, 0.85), name, rough=False)
            s.path(smooth(wing[1:5]), stroke=second, width=3.4)
    elif style in ARMOUR:
        laid = draw_armour(s, garment, lambda: draw_necklaces(s, items, f.collar_x, f.collar_y + 1, 18))
        _under(s)
    if f.bust and style not in (*ARMOUR, "robe", "shirt", "apron", "cowl", *BASIC):
        _bust(s, "cloth", colour)
    if style in ("gown", "low_gown", "kirtle"):  # on the bare skin
        draw_necklaces(s, items, n + 6, base - 21)
    elif style not in ("doublet", "cowl", "high_collar", "fur", "shawl") and not (style in ARMOUR and laid):
        draw_necklaces(s, items, f.collar_x, f.collar_y + 1)
    draw_brooches(s, items)
    if garment.get("cloak"):
        cloak = garment["cloak"]
        for side, name in ((1, "cloakr"), (-1, "cloakl")):
            edge = [(CX + side * (n + 9), base - 23), (CX + side * (n + 20), base + 10), (CX + side * (n + 40), base + 60), (CX + side * (n + 46), HEIGHT + 10)]
            out = [(CX + side * (f.shoulder + 30), HEIGHT + 10), (CX + side * (f.shoulder + 20), base + 64), (CX + side * (f.shoulder * 0.9 + 8), base + 18), (CX + side * (n + 24), base - 15)]
            _cloth(s, smooth(edge) + "L" + smooth(out)[1:] + "Z", cloak, name, folds=[
                [(CX + side * (n + 38), base + 6), (CX + side * (n + 64), base + 50), (CX + side * (n + 68), HEIGHT)], [(CX + side * (n + 60), base + 4), (CX + side * (f.shoulder - 4), base + 52), (CX + side * (f.shoulder + 4), HEIGHT)]])
        s.path(smooth([(CX - n - 20, base + 14), (CX, base + 30), (CX + n + 20, base + 14)]), stroke="#9a7a35", width=3.2)
        for side in (-1, 1):
            if garment.get("clasp") == "leaf":
                leaf(s, CX + side * (n + 13), base + 14, 11, "#a9adb0", side * -math.pi / 2)
            else:
                s.add(f'<circle cx="{_f(CX + side * (n + 20))}" cy="{_f(base + 14)}" r="6.5" fill="#b8923f" stroke="#4d3812" stroke-width="1.2"/>')


def _round_the_head(s):
    """A line from one edge of the hair to the other, lower in front."""
    f = s.face
    thick = {"crop": 4, "bun": 7, "braid": 8, "two_braids": 8, "waves": 12, "curly": 11, "curls": 16, "shaved": 3, "wild": 12}.get(s.looks["hairstyle"], 9)
    wide = f.skull * 0.945 + thick * 0.9
    return [(CX + wide * k / 6, f.crown + 57 - 11 * (k / 6) ** 2) for k in range(-6, 7)]


def _headgear(sheet, item, colour):
    """Drawn over the hair."""
    s, f = sheet, sheet.face
    if item == "headband":
        line = _round_the_head(s)
        s.path(smooth(line), stroke=tint(colour, 0.25), width=10.5)
        s.path(smooth(line), stroke=colour, width=8.5)
        s.path(smooth(line), stroke=mix(colour, "#fff0c0", 0.5), width=1.2, opacity=0.8, extra=' stroke-dasharray="3 4"')
        return
    if item == "goggles":  # pushed up on the forehead
        line = [(x, y + 2) for x, y in _round_the_head(s)]
        for tone, width in ((tint(colour, 0.25), 9), (colour, 7)):
            s.path(smooth(line), stroke=tone, width=width)
        for side in (-1, 1):
            x, y = CX + side * 20, f.crown + 58
            s.spot(x + 2, y + 9, 17, 10, s.deep, 0.45, 4)
            s.add(f'<circle cx="{x}" cy="{_f(y)}" r="16" fill="#a87f35" stroke="#4d3812" stroke-width="1.4"/><circle cx="{x}" cy="{_f(y)}" r="11.5" fill="#39484a" stroke="#5f4718" stroke-width="1.4"/>'
                  f'<circle cx="{x - 4}" cy="{_f(y - 4)}" r="3" fill="#c9dcd8" opacity="0.8"/>')
            s.path(f"M{x - 13} {_f(y - 4)}q3 -9 11 -10", stroke="#e6c981", width=1.6, opacity=0.8)
        return
    top = _scalp(f, 13)
    if item == "helmet":  # an open helmet with a nose guard
        w, y = f.skull, f.crown
        steel, trim = "#8d949b", colour or "#96683a"
        rim = [(CX - w - 9, f.eye_y - 14), (CX - w * 0.9, y + 66), (CX - w * 0.5, y + 53), (CX, y + 49), (CX + w * 0.5, y + 53), (CX + w * 0.9, y + 66), (CX + w + 9, f.eye_y - 14)]
        _cloth(s, smooth([(CX - w - 13, f.eye_y - 14)] + top[1:-1] + [(CX + w + 13, f.eye_y - 14)]) + "L" + smooth(rim[::-1])[1:] + "Z", steel, "helmet", rough=False)
        s.path(smooth([(CX - 40, y + 38), (CX - 36, y + 22), (CX - 24, y + 11)]), stroke="#eef2f5", width=8, opacity=0.5, blur=4)
        s.path(smooth(rim), stroke=tint(trim, 0.3), width=13)
        s.path(smooth(rim), stroke=trim, width=10.5)
        s.path(smooth([(CX, y - 13), (CX, y + 20), (CX, y + 48)]), stroke=tint(trim, 0.3), width=12)
        s.path(smooth([(CX, y - 13), (CX, y + 20), (CX, y + 48)]), stroke=trim, width=9.5)
        guard = [(CX - 6, y + 46), (CX - 5, f.eye_y + 6), (CX - 8, f.nose_y - 19), (CX, f.nose_y - 13), (CX + 8, f.nose_y - 19), (CX + 5, f.eye_y + 6), (CX + 6, y + 46)]
        _cloth(s, "M" + "L".join(f"{_f(a)} {_f(b)}" for a, b in guard) + "Z", trim, "guard", rough=False)
        for a, b in (_along(rim, k / 8) for k in range(1, 8)):
            s.add(f'<circle cx="{_f(a)}" cy="{_f(b)}" r="2.2" fill="{mix(trim, "#ffffff", 0.45)}" stroke="{tint(trim, 0.3)}" stroke-width="0.7"/>')
    elif item == "pointed_cap":  # felt, its tip fallen to one side
        w, y = f.skull, f.crown
        body = [(CX - w - 7, y + 46), (CX - w - 6, y + 12), (CX - w * 0.55, y - 22), (CX - 4, y - 46), (CX + 40, y - 56), (CX + w + 6, y - 36), (CX + w + 34, y + 4), (CX + w + 12, y - 8), (CX + w * 0.86, y - 8),
                (CX + w + 4, y + 18), (CX + w + 7, y + 46), (CX, y + 30)]
        _cloth(s, smooth(body, True), colour, "cap", rough=True, folds=[[(CX + 6, y - 34), (CX + 34, y - 24), (CX + w * 0.8, y - 10)], [(CX - 40, y + 22), (CX - 42, y - 2), (CX - 22, y - 20)]])
        band = [(CX - w - 7, y + 50), (CX - w * 0.6, y + 36), (CX, y + 31), (CX + w * 0.6, y + 36), (CX + w + 7, y + 50)]
        s.path(smooth(band), stroke=tint(colour, 0.25), width=14)
        s.path(smooth(band), stroke=mix(colour, "#e8dcc0", 0.45), width=11.5)
        s.spot(CX, y + 54, w * 0.9, 6, s.deep, 0.4, 4)
    elif item == "circlet":
        chosen = s.looks.get("circlet") or {"kind": "circlet", "metal": "gold", "stone": "sapphire"}
        draw_circlet(s, chosen["kind"], chosen["metal"], chosen["stone"], _round_the_head(s))
    elif item == "coif":  # a linen cap tied under the chin
        line = [(CX - f.skull - 3, f.eye_y + 12), (CX - f.skull * 0.93, f.eye_y - 30), (CX - f.skull * 0.6, f.crown + 34), (CX, f.crown + 26), (CX + f.skull * 0.6, f.crown + 34),
                (CX + f.skull * 0.93, f.eye_y - 30), (CX + f.skull + 3, f.eye_y + 12)]
        over = [(CX - f.skull - 14, f.eye_y + 22)] + top[1:-1] + [(CX + f.skull + 14, f.eye_y + 22)]
        _cloth(s, smooth(over) + "L" + smooth(line[::-1])[1:] + "Z", colour, "coif", folds=[
            [(CX - 40, f.crown + 30), (CX - 52, f.crown + 14), (CX - 50, f.crown + 2)], [(CX + 30, f.crown + 26), (CX + 44, f.crown + 8)], [(CX - 4, f.crown + 22), (CX - 8, f.crown - 10)]])
        s.path(smooth(line), stroke=tint(colour, 0.6), width=2.5, opacity=0.8)
    elif item in ("scarf", "hood"):
        line = [(CX - f.jaw_x - 2, f.jaw_y + 4), (CX - f.cheek - 1, f.nose_y - 14), (CX - f.skull * 0.94, f.eye_y - 28), (CX - f.skull * 0.55, f.crown + 30), (CX, f.crown + 23)]
        line += mirror(line[:-1])[::-1]
        over = [(CX - f.neck - 34, f.neck_y + 12), (CX - f.skull - 20, f.chin - 6), (CX - f.skull - 17, f.eye_y)] + top[2:-2] + [
            (CX + f.skull + 17, f.eye_y), (CX + f.skull + 20, f.chin - 6), (CX + f.neck + 34, f.neck_y + 12)]
        if item == "hood":  # wool, with a peak
            over = [(CX + (x - CX) * 1.05, y - 13 * max(0, 1 - abs(x - CX) / 70)) for x, y in over]
        low = [(CX + 24, f.chin + 44), (CX + f.chin_x + 4, f.chin + 8), (CX + f.jaw_x * 0.9, f.jaw_y + 16)]
        d = smooth(over) + "L" + smooth(low)[1:] + "L" + smooth(line[::-1])[1:] + "L" + smooth(mirror(low)[::-1])[1:] + "Z"
        _cloth(s, d, colour, "scarf", folds=[[(CX + side * (f.skull + 2), f.eye_y - 40), (CX + side * (f.skull + 8), f.eye_y + 30), (CX + side * (f.neck + 14), f.chin + 30)] for side in (-1, 1)]
               + [[(CX - 30, f.crown + 24), (CX - 46, f.crown + 6)], [(CX + 22, f.crown + 22), (CX + 34, f.crown + 2)]])
        s.path(smooth(line), stroke=tint(colour, 0.5), width=2, opacity=0.8)
    elif item == "straw":
        w, y = f.skull, f.crown
        crown = [(CX - w - 2, y + 44), (CX - w * 0.94, y + 4), (CX - w * 0.6, y - 20), (CX, y - 27), (CX + w * 0.6, y - 20), (CX + w * 0.94, y + 4), (CX + w + 2, y + 44)]
        brim = [(CX - w - 66, y + 56), (CX - w - 10, y + 34), (CX, y + 26), (CX + w + 10, y + 34), (CX + w + 66, y + 56), (CX + w, y + 60), (CX, y + 53), (CX - w, y + 60)]
        for d, name, turn in ((smooth(crown) + "Z", "straw", 4), (smooth(brim, True), "strawbrim", 11)):
            _cloth(s, d, "#c2a260", name, rough=False)
            s.group(name)
            weave = "".join(f"M{x} {_f(y - 30)}l{turn} 100M{x + turn} {_f(y - 30)}l{-turn} 100" for x in range(40, 365, 6))
            s.path(weave, stroke="#70562a", width=0.8, opacity=0.45)
            s.path("".join(f"M40 {_f(y - 26 + 6 * k)}q160 -14 320 0" for k in range(16)), stroke="#e9d397", width=1, opacity=0.45)
            s.end()
            if name == "straw":
                s.path(smooth([(CX - w - 2, y + 34), (CX, y + 24), (CX + w + 2, y + 34)]), stroke=colour, width=11, opacity=0.95)
        s.spot(CX, y + 62, w, 9, s.deep, 0.45, 5)
    elif item == "cap":  # soft wool, hanging to one side
        w, y = f.skull, f.crown
        body = [(CX - w - 6, y + 40), (CX - w - 12, y + 8), (CX - w * 0.55, y - 24), (CX + 10, y - 32), (CX + w * 0.8, y - 22), (CX + w + 26, y + 8), (CX + w + 24, y + 38), (CX + w + 4, y + 46),
                (CX, y + 32)]
        _cloth(s, smooth(body, True), colour, "cap", rough=False, folds=[[(CX + 30, y + 24), (CX + w * 0.8, y + 2), (CX + w + 12, y + 14)], [(CX - 34, y + 24), (CX - 46, y + 2), (CX - 30, y - 14)],
                                                                      [(CX + w - 8, y + 34), (CX + w + 8, y + 24)]])
        band = [(CX - w - 5, y + 48), (CX - w * 0.6, y + 34), (CX, y + 29), (CX + w * 0.6, y + 34), (CX + w + 5, y + 48)]
        s.path(smooth(band), stroke=tint(colour, 0.25), width=13)
        s.path(smooth(band), stroke=tint(colour, 0.75), width=10.5)
        s.spot(CX, y + 52, w * 0.9, 6, s.deep, 0.4, 4)
    elif item == "hat":  # felt, with a turned-up brim
        brim = [(CX - f.skull - 48, f.crown + 64), (CX - f.skull - 12, f.crown + 40), (CX - 40, f.crown + 28), (CX, f.crown + 25), (CX + 44, f.crown + 27), (CX + f.skull + 14, f.crown + 36),
                (CX + f.skull + 50, f.crown + 54), (CX + f.skull + 8, f.crown + 58), (CX + 44, f.crown + 52), (CX, f.crown + 50), (CX - 48, f.crown + 54), (CX - f.skull - 6, f.crown + 64)]
        crown = [(CX - f.skull - 4, f.crown + 46), (CX - f.skull * 1.0, f.crown + 8), (CX - f.skull * 0.72, f.crown - 16), (CX - 22, f.crown - 17), (CX + 6, f.crown - 11), (CX + 34, f.crown - 21),
                 (CX + f.skull * 0.86, f.crown - 8), (CX + f.skull * 1.02, f.crown + 14), (CX + f.skull + 4, f.crown + 46)]
        _cloth(s, smooth(crown) + "Z", colour, "hat", folds=[
            [(CX + 6, f.crown - 10), (CX + 14, f.crown + 4), (CX + 10, f.crown + 22)], [(CX - 46, f.crown - 6), (CX - 40, f.crown + 12)]])
        _cloth(s, smooth(brim, True), tint(colour, 0.9), "brim")
        s.spot(CX, f.crown + 58, f.skull, 9, s.deep, 0.45, 5)


def _overlays(sheet, marks):
    s, f, rng = sheet, sheet.face, sheet.rng
    s.group("head")
    for mark in marks:
        if mark == "freckles":
            for _k in range(95):
                x, y = CX + s.wobble(58), f.eye_y + 12 + rng.random() * 34 - 8 * (rng.random() < 0.2)
                s.add(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(0.5 + rng.random() * 0.9)}" fill="{s.deep}" opacity="{0.14 + 0.22 * rng.random():.2f}"/>')
        elif mark == "dirt":
            for _k in range(9):
                x, y = CX + s.wobble(60), f.brow_y - 30 + rng.random() * 150
                s.spot(x, y, 7 + 9 * rng.random(), 3 + 4 * rng.random(), "#4a3826", 0.20 + 0.12 * rng.random(), 3, s.wobble(60))
            specks = "".join(f"M{_f(CX + s.wobble(64))} {_f(f.brow_y - 30 + rng.random() * 150)}l0.5 0.5" for _k in range(70))
            s.path(specks, stroke="#37291b", width=1.1, opacity=0.40)
        elif mark == "soot":
            for x, y, w in ((-40, 30, 20), (34, -44, 18), (44, 42, 13), (-8, -50, 12)):
                s.spot(CX + x, f.eye_y + y, w, 6, "#211d1b", 0.34, 4, s.wobble(40))
        elif mark == "pockmarks":  # its own random numbers, so the rest of the portrait stays
            pits = make_rng(s.looks["seed"], "pockmarks")
            for x, y in _skin_spots(f, pits, 30, ("cheeks", "cheeks", "forehead", "chin")):
                r = 0.9 + 0.9 * pits.random()
                s.add(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r)}" fill="{s.deep}" opacity="0.30"/>')
                s.path(f"M{_f(x - r)} {_f(y + r * 0.6)}Q{_f(x)} {_f(y + r * 1.6)} {_f(x + r)} {_f(y + r * 0.6)}", stroke=s.light, width=0.6, opacity=0.6)
        elif mark in ("scar_cheek", "scar_brow", "scar_lip"):
            side = -1 if rng.random() < 0.5 else 1
            if mark == "scar_cheek":
                line = [(CX + side * 58, f.eye_y + 18), (CX + side * 45, f.eye_y + 36), (CX + side * 36, f.mouth_y - 4)]
            elif mark == "scar_brow":
                line = [(CX + side * 30, f.brow_y - 20), (CX + side * 35, f.brow_y), (CX + side * 37, f.eye_y - 12)]
            else:
                line = [(CX + side * 11, f.nose_y + 9), (CX + side * 13, f.mouth_y), (CX + side * 11, f.mouth_y + 14)]
            d = smooth([(x + s.wobble(1.5), y) for x, y in line])
            s.path(d, stroke=s.deep, width=4.5, opacity=0.45, blur=1)
            s.path(d, stroke=mix(s.blush, "#f2d2c2", 0.5), width=2.2, opacity=0.95)
            s.path(d, stroke=mix(s.light, "#ffffff", 0.4), width=0.8, opacity=0.8)
            if mark == "scar_cheek":
                ticks = "".join(f"M{_f(x - 3)} {_f(y - side)}l6 {_f(side * 2)}" for x, y in (_along(line, t) for t in (0.25, 0.5, 0.75)))
                s.path(ticks, stroke=s.deep, width=0.8, opacity=0.6)
    s.end()


def _skin_spots(face, rng, count, places=("cheeks", "forehead", "chin", "temples")):
    """Points on the skin of the face, away from the eyes and the mouth."""
    f, found, tries = face, [], 0
    while len(found) < count and tries < count * 30:
        tries += 1
        place = rng.choice(places)
        if place == "forehead":
            y = f.brow_y - 44 + rng.random() * 34
            x = CX + (rng.random() * 2 - 1) * (f.edge(y) - 16) * 0.8
        elif place == "cheeks":
            y = f.eye_y + 16 + rng.random() * (f.nose_y - f.eye_y)
            x = CX + rng.choice((-1, 1)) * (20 + rng.random() * (f.edge(y) - 32))
        elif place == "chin":
            y = f.mouth_y + 14 + rng.random() * max(4.0, f.chin - f.mouth_y - 22)
            x = CX + (rng.random() * 2 - 1) * max(6.0, f.edge(y) - 14)
        else:
            y = f.brow_y - 12 + rng.random() * (f.eye_y - f.brow_y + 16)
            x = CX + rng.choice((-1, 1)) * (f.edge(y) - 8 - rng.random() * 12)
        eye = min(((x - (CX + side * 36)) / 24) ** 2 + ((y - f.eye_y) / 13) ** 2 for side in (-1, 1))
        mouth = ((x - CX) / 32) ** 2 + ((y - f.mouth_y) / 13) ** 2
        if eye > 1 and mouth > 1:
            found.append((x, y))
    return found


def _sickness(sheet, sickness):
    """What an illness shows on the face (engine/looks.SIGNS), more strongly
    in bed. Its own random numbers, so the rest of the portrait stays."""
    s, f, signs, k = sheet, sheet.face, sickness["signs"], sickness["strength"]
    rng = make_rng(sheet.looks["seed"], "sickness")
    eyes = [CX + side * (32.5 + 2.5 * f.s["eye_spacing"] + 0.8 * f.s["face_width"]) for side in (-1, 1)]
    if "clouded" in signs:  # a milky film over the eyes
        for name, ex in zip(("eyel", "eyer"), eyes):
            s.group(name)
            s.add(f'<circle cx="{_f(ex - 0.4)}" cy="{_f(f.eye_y - 0.9)}" r="7.2" fill="#e6ecec" opacity="{0.3 + 0.25 * k:.2f}"/>')
            s.end()
    if "bloodshot" in signs:  # red veins over the whites, the rims reddened
        for name, ex in zip(("eyel", "eyer"), eyes):
            s.group(name)
            s.spot(ex, f.eye_y, 16, 7, "#c8453c", 0.22 + 0.15 * k, 2)
            veins = ""
            for side in (-1, 1):
                for _k in range(4):
                    x, y = ex + side * (16 - rng.random() * 3), f.eye_y + rng.uniform(-3, 3)
                    veins += f"M{_f(x)} {_f(y)}q{_f(-side * 3)} {_f(rng.uniform(-2, 2))} {_f(-side * (5 + rng.random() * 3))} {_f(rng.uniform(-2, 2))}"
            s.path(veins, stroke="#b02a26", width=0.6, opacity=0.8)
            s.end()
    s.group("head")
    if "sunken" in signs:  # hollow cheeks and temples, dark sockets
        for side in (-1, 1):
            s.spot(CX + side * (f.edge(f.nose_y) - 16), f.nose_y + 2, 13, 26, s.deep, 0.30 * k + 0.12, 7)
            s.spot(CX + side * (f.edge(f.brow_y) - 8), f.brow_y - 4, 9, 18, s.deep, 0.22 * k + 0.08, 5)
        for ex in eyes:
            s.spot(ex, f.eye_y + 2, 21, 13, s.ink, 0.22 * k + 0.08, 5)
    if "burning" in signs:  # the brow and temples glow
        s.spot(CX, f.brow_y - 24, 52, 18, "#d0281e", 0.30 * k + 0.12, 9)
        for side in (-1, 1):
            s.spot(CX + side * (f.edge(f.brow_y) - 12), f.brow_y - 2, 14, 18, "#d0281e", 0.28 * k + 0.1, 7)
            s.spot(CX + side * 46, f.eye_y + 36, 22, 13, "#c4302a", 0.22 * k + 0.06, 9)
    if "rings" in signs:
        for ex in eyes:
            s.spot(ex, f.eye_y + 13, 16, 6, mix(s.deep, "#3c2f4a", 0.35), 0.40 * k + 0.15, 3)
    if "flush" in signs:
        for side in (-1, 1):
            s.spot(CX + side * 46, f.eye_y + 36, 24, 15, "#c4302a", 0.30 * k + 0.08, 9)
        s.spot(CX, f.brow_y - 26, 40, 12, "#c4302a", 0.12 * k + 0.04, 9)
        s.spot(CX, f.nose_y - 4, 9, 7, "#c4302a", 0.20 * k, 4)
    if "blue_lips" in signs:
        s.spot(CX, f.mouth_y + 2, 26, 7, "#56638f", 0.32 * k + 0.1, 2)
    if "veins" in signs:
        for side in (-1, 1):
            x0, y0 = CX + side * (f.edge(f.brow_y) - 6), f.brow_y - 6
            for turn in (-0.5, 0.2, 0.8):
                line = [(x0, y0)]
                for _k in range(4):
                    x, y = line[-1]
                    line.append((x - side * (5 + rng.random() * 4), y + 9 * math.sin(turn + rng.uniform(-0.4, 0.4))))
                s.path(smooth(line), stroke="#3e2c4c", width=1.0, opacity=0.30 * k + 0.1)
    if "rash" in signs:
        for x, y in _skin_spots(f, rng, round(40 + 50 * k)):
            s.spot(x, y, 2.5 + 3.5 * rng.random(), 2 + 3 * rng.random(), "#c23a30", 0.18 + 0.22 * rng.random() * k + 0.08, 2)
    if "cracks" in signs:
        for x, y in _skin_spots(f, rng, round(9 + 9 * k)):
            s.spot(x, y, 11 + 7 * rng.random(), 7 + 5 * rng.random(), "#7d705a", 0.45 * k + 0.15, 4, rng.uniform(-40, 40))
            for _flake in range(3):  # pale flakes lifting at the edges
                fx, fy = x + rng.uniform(-9, 9), y + rng.uniform(-5, 5)
                s.path(f"M{_f(fx)} {_f(fy)}l{_f(rng.uniform(2, 4))} {_f(rng.uniform(-1.5, 1.5))}", stroke="#e4dccb", width=1.2, opacity=0.7)
            line = [(x - 8, y + rng.uniform(-2, 2)), (x - 2, y + rng.uniform(-3, 3)), (x + 4, y + rng.uniform(-3, 3)), (x + 9, y + rng.uniform(-2, 2))]
            s.path("M" + "L".join(f"{_f(a)} {_f(b)}" for a, b in line) + f"M{_f(line[1][0])} {_f(line[1][1])}l{_f(rng.uniform(-3, 3))} {_f(rng.uniform(3, 6))}",
                   stroke=s.ink, width=1.1, opacity=0.8)
    if "sores" in signs:
        for x, y in _skin_spots(f, rng, round(3 + 4 * k), ("cheeks", "chin", "forehead")):
            rx = 4 + 3.5 * rng.random()
            s.spot(x, y, rx + 3, rx + 2, "#8e2e26", 0.45, 2)
            s.add(f'<ellipse cx="{_f(x)}" cy="{_f(y)}" rx="{_f(rx)}" ry="{_f(rx * 0.75)}" fill="#a9443a" stroke="#6e2420" stroke-width="0.6"/>')
            s.add(f'<ellipse cx="{_f(x)}" cy="{_f(y + 0.5)}" rx="{_f(rx * 0.6)}" ry="{_f(rx * 0.4)}" fill="#d6b56a" opacity="0.75"/>')
            s.add(f'<circle cx="{_f(x - rx * 0.3)}" cy="{_f(y - rx * 0.3)}" r="1.1" fill="#fffdf2" opacity="0.85"/>')
    if "pustules" in signs:
        for x, y in _skin_spots(f, rng, round(14 + 18 * k)):
            r = 1.4 + 1.2 * rng.random()
            s.spot(x, y, r + 2.2, r + 2.0, "#b8443a", 0.55, 1)
            s.add(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r)}" fill="#eed58a" stroke="#a5553a" stroke-width="0.4"/>')
            s.add(f'<circle cx="{_f(x - r * 0.35)}" cy="{_f(y - r * 0.4)}" r="{_f(r * 0.35)}" fill="#fffbea" opacity="0.9"/>')
    if "sweat" in signs:
        s.spot(CX - 8, f.brow_y - 28, 34, 9, "#ffffff", 0.16 + 0.1 * k, 5)
        for x, y in _skin_spots(f, rng, round(5 + 6 * k), ("forehead", "temples")):
            s.add(f'<ellipse cx="{_f(x)}" cy="{_f(y)}" rx="1.2" ry="1.8" fill="#fffdf6" opacity="0.5"/>')
            s.path(f"M{_f(x - 1.3)} {_f(y + 1.2)}Q{_f(x)} {_f(y + 2.8)} {_f(x + 1.3)} {_f(y + 1.2)}", stroke=s.deep, width=0.5, opacity=0.5)
    s.end()


def hair_colours(looks):
    """The colours the strands take, with grey mixed in."""
    hair = looks["hair"]
    grey = looks["grey"]
    silver = "#d9d5cc"
    dark = mix(tint(hair["primary"], 0.50, 0.46, 0.43), "#8b8780", 0.85 * max(0.0, grey - 0.3) / 0.7)
    return {"primary": hair["primary"], "secondary": hair["secondary"], "accent": hair["accent"], "dark": dark, "strand": mix(dark, hair["primary"], 0.40),
            "ink": tint(dark, 0.5), "grey": grey, "silver": silver}


def portrait(looks, title="", background=True):
    """The SVG of a person's bust. looks: engine/looks.py. background: False
    leaves it transparent."""
    s = _Sheet(looks)
    colours = hair_colours(looks)
    style = looks["hairstyle"]
    covered, hat = looks["headgear"] in ("scarf", "coif", "hood"), looks["headgear"] in ("hat", "straw", "cap", "helmet", "pointed_cap")
    if covered or hat:
        style = PRESSED.get(style, style)
    s.defs.append(f'<radialGradient id="{s.id}back" cx="0.42" cy="0.36" r="0.8"><stop offset="0" stop-color="#d8ccb0"/>'
                  f'<stop offset="0.55" stop-color="#b3a281"/><stop offset="1" stop-color="#6d5d43"/></radialGradient>')
    if background:
        s.add(f'<rect width="{WIDTH}" height="{HEIGHT}" fill="url(#{s.id}back)"/>')
    hatch = "".join(f"M{_f(x + s.wobble(2))} 0l{_f(-70 + s.wobble(4))} {HEIGHT}" for x in range(-10, 490, 6))
    if background:
        s.path(hatch, stroke="#4c3d27", width=0.7, opacity=0.16)
    _gear_back(s, looks.get("slung"), looks.get("quiver"))
    if not (covered and style not in LOOSE + ("braid", "two_braids")):
        _hair_back(s, style if looks["headgear"] not in ("scarf", "hood") else "none", colours)
    if style in ("bun", "topknot") and not covered and not hat:
        _bun(s, colours)
    _neck(s)
    livery = looks.get("livery")
    s.under = (lambda: _livery(s, livery)) if livery else None
    _clothes(s, looks["clothes"], looks["accessories"])
    _under(s)  # garments that drew no necklaces
    _straps(s)  # garments that have no necklaces drawn
    pointed = s.face.point > 0.2  # these are drawn over the hair
    if not pointed:
        _ears(s)
    _head(s)
    if not pointed:
        draw_earrings(s, looks["accessories"])
    s.group("head")
    for side in (-1, 1):
        _eye(s, side)
    s.end()
    _nose(s)
    _mouth(s)
    _age_lines(s)
    _overlays(s, looks["marks"])
    if looks.get("sickness"):
        _sickness(s, looks["sickness"])
    for side in (-1, 1):
        _brow(s, side, CX + side * (32.5 + 2.5 * s.face.s["eye_spacing"]), colours)
    _beard(s, looks["beard"], colours)
    if looks.get("tusks"):
        _tusks(s, looks["tusks"])
    _hair_front(s, "swept" if covered and style in LOOSE + ("bowl", "curls") else style, colours)
    if pointed and not covered:
        _ears(s)
        draw_earrings(s, looks["accessories"])
    if style == "temple_braids" and not covered:
        for side in (-1, 1):
            _braid(s, colours, CX + side * (s.face.edge(s.face.eye_y) + 1), s.face.eye_y - 34, s.face.neck_y + 40, size=6)
    if style == "two_braids" and looks["headgear"] not in ("scarf", "hood"):
        for side in (-1, 1):
            _braid(s, colours, CX + side * _braid_at(s.face, style), s.face.chin + 4, 425, size=12,
                   lean=side * BRAID_LEAN, settle=s.face.neck_y + 6)
    if style == "braid" and looks["headgear"] not in ("scarf", "hood"):
        _braid(s, colours, CX + _braid_at(s.face, style), s.face.chin + 4, 440, lean=BRAID_LEAN,
               settle=s.face.neck_y + 6)
    if looks["headgear"]:
        _headgear(s, looks["headgear"], looks["headgear_colour"])
    blurs = "".join(f'<filter id="{s.id}b{size}" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="{size * 0.8:.1f}"/></filter>'
                    for size in (1, 2, 3, 4, 5, 7, 9))
    label = f' role="img" aria-label="{title}"' if title else ' aria-hidden="true"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="8 0 {WIDTH - 16} {HEIGHT}" fill="none" stroke-linecap="round" stroke-linejoin="round" class="portrait-svg"{label}>'
            f'<defs>{blurs}{"".join(s.defs)}</defs>{"".join(s.out)}</svg>')

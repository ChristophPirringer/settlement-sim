"""What stands round a coat of arms besides the crown and the branches
(engine/heraldry.py): a helmet over the shield with its mantling, the twisted
wreath (torse) and the crest on it, and supporters on either side standing on
a mound. Pure Python.

Drawn in the shield's units (0 to 200 across, 0 to 240 down, y downwards).
Helmets, mantling and crests belong to persons and families and are rare on
towns' arms; supporters are common on the arms of great towns.

  helmet      "" | "tilting" (closed, of steel: a burgher's) | "barred" (of
              steel with gold bars: a noble's) | "royal" (gold, barred)
  mantling    cloth falling from the helmet in the arms' two tinctures
  crest       "" | "plumes" | "wings" | "horns" | "charge" (the main charge
              again), on a torse in the two tinctures
  supporters  "" | "lions" | "bears" | "wolves" | "stags", rampant
"""
import math

from .drawing import f_, mix, smooth, tint
from .heraldry_charges import DRAWINGS, _circle, moved

HELMETS = ("", "tilting", "barred", "royal")
CRESTS = ("", "plumes", "wings", "horns", "charge")
SUPPORTERS = ("", "lions", "bears", "wolves", "stags")
STEEL, STEEL_EDGE = "#b9bfc4", "#3d4247"
GOLD, GOLD_EDGE = "#e3b23c", "#6b4c12"
INK = "#1f1b17"
HELM_TOP = -104  # where the torse lies
# The heads of the supporters: (charge, variant), drawn facing the shield.
HEADS = {"lions": ("lion", 1), "bears": ("bear", 1), "wolves": ("wolf", 0), "stags": ("stag", 0)}
BEAST_COLOURS = {"lions": ("#e3b23c", "#6b4c12"), "bears": ("#6b4a32", "#2a1d12"), "wolves": ("#8a8780", "#2f2d2a"),
                 "stags": ("#a8723f", "#3d2812")}


def box(arms, box):
    """The picture's frame (x, y, width, height) grown for the ornaments."""
    x0, y0, w, h = box
    x1, y1 = x0 + w, y0 + h
    if arms["mantling"]:
        x0, x1 = min(x0, -84), max(x1, 284)
    if arms["helmet"]:
        y0 = min(y0, -134 if not arms["crest"] else -232)
    if arms["supporters"]:
        x0, x1, y1 = min(x0, -170), max(x1, 370), max(y1, 304)
    return x0, y0, x1 - x0, y1 - y0


def _p(points, closed=True):
    return "M" + "L".join(f"{f_(x)} {f_(y)}" for x, y in points) + ("Z" if closed else "")


def _mirror(points):
    return [(200 - x, y) for x, y in points]


# --- Mantling ---------------------------------------------------------------------------------

def mantling(s, colour, lining):
    """Two falls of cloth from the helmet down the sides of the shield, cut
    into leaf-like lobes, the lining showing where they turn."""
    for side in (-1, 1):
        def put(points):
            return points if side < 0 else _mirror(points)
        # The outer fall, from the helmet out and down.
        outer = [(92, -96), (60, -92), (26, -76), (0, -50), (-30, -40), (-20, -20), (-52, -6), (-40, 14), (-66, 34), (-46, 50),
                 (-70, 78), (-44, 88), (-56, 120), (-30, 118), (-30, 150), (-8, 132), (2, 150), (10, 120), (2, 90), (6, 40),
                 (24, 10), (50, -20), (80, -50), (96, -70)]
        s.path(smooth(put(outer), True), fill=colour, stroke=INK, width=2)
        # Where it turns: the lining in the other tincture.
        for lobe in ([(-30, -40), (-12, -36), (-20, -20)], [(-52, -6), (-30, -2), (-40, 14)], [(-66, 34), (-40, 40), (-46, 50)],
                     [(-70, 78), (-44, 80), (-44, 88)], [(-56, 120), (-36, 110), (-30, 118)], [(-30, 150), (-16, 130), (-8, 132)]):
            s.path(smooth(put(lobe), True), fill=lining, stroke=INK, width=1.4)
        # Folds.
        for fold in ([(70, -78), (30, -56), (0, -24), (-20, 20)], [(56, -54), (20, -20), (-10, 40), (-26, 100)], [(30, -10), (0, 60), (-6, 110)]):
            s.path(smooth(put(fold)), stroke=tint(colour, 0.45), width=1.6, opacity=0.8)


# --- The helmet -------------------------------------------------------------------------------

def helmet(s, kind):
    """Front-facing, its foot on the top of the shield."""
    face, edge = (GOLD, GOLD_EDGE) if kind == "royal" else (STEEL, STEEL_EDGE)
    half = [(100, -102), (122, -98), (136, -82), (140, -58), (138, -36), (150, -18), (162, -4), (150, 4), (100, 6)]
    shell = half + _mirror(half[-2:0:-1])
    s.path(smooth(shell, True), fill=face, stroke=INK, width=2.4)
    s.path(smooth([(100, -100), (100, -20)]), stroke=mix(face, "#ffffff", 0.5), width=3, opacity=0.6)  # the ridge's light
    s.path(smooth([(70, -24), (100, -14), (130, -24)]), stroke=edge, width=1.6)
    if kind == "tilting":  # closed: an eye slit and breathing holes
        s.path(_p([(72, -64), (128, -64), (126, -56), (74, -56)]), fill="#151210")
        for x in (84, 92, 108, 116):
            for y in (-40, -32):
                s.path(_circle(x, y, 1.8), fill="#151210")
    else:  # a grille of bars over a dark opening
        s.path(smooth([(72, -70), (100, -76), (128, -70), (126, -34), (100, -28), (74, -34)], True), fill="#151210")
        bar = GOLD if kind == "barred" else mix(GOLD, "#fff2c0", 0.3)
        for x in (80, 90, 100, 110, 120):
            s.path(f"M{x} {-73 if x != 100 else -75}L{x} {-32 if x != 100 else -29}", stroke=INK, width=4.6)
            s.path(f"M{x} {-73 if x != 100 else -75}L{x} {-32 if x != 100 else -29}", stroke=bar, width=3)
    # A medallion on a chain at the neck for the noble and royal helmets.
    if kind != "tilting":
        s.path("M72 -6Q100 8 128 -6", stroke=GOLD_EDGE, width=3)
        s.path(_circle(100, 4, 7), fill=GOLD, stroke=INK, width=1.4)


def torse(s, colour, metal):
    """The twisted wreath on top of the helmet, in six turns."""
    left, right, y = 64, 136, HELM_TOP
    step = (right - left) / 6
    for k in range(6):
        x = left + k * step
        fill = metal if k % 2 == 0 else colour
        s.path(smooth([(x, y + 7), (x + step * 0.3, y - 8), (x + step + 4, y - 7), (x + step * 0.7, y + 8)], True), fill=fill, stroke=INK, width=1.4)


# --- The crest ------------------------------------------------------------------------------

def crest(s, kind, colour, metal, charge_kind, variant, draw_charge):
    """On the torse, rising up to about y -224."""
    base = HELM_TOP - 6
    if kind == "plumes":  # five ostrich feathers, fanned, in turn
        for k, turn in enumerate((-34, -17, 0, 17, 34)):
            fill = metal if k % 2 == 0 else colour
            a = math.radians(turn)
            tip = (100 + math.sin(a) * 112, base - math.cos(a) * 112)
            mid = (100 + math.sin(a) * 64 + 10 * math.cos(a), base - math.cos(a) * 64)
            feather = [(100 - 4, base), (mid[0] - 14, mid[1]), (tip[0] - 4, tip[1] + 6), tip, (tip[0] + 10, tip[1] + 14), (mid[0] + 12, mid[1] + 4), (100 + 4, base)]
            s.path(smooth(feather, True), fill=fill, stroke=INK, width=1.6)
            s.path(smooth([(100, base), mid, tip]), stroke=tint(fill, 0.5), width=1, opacity=0.8)
    elif kind == "wings":  # a pair of wings, raised
        for side in (-1, 1):
            wing = [(100 + side * 4, base), (100 + side * 10, base - 40), (100 + side * 20, base - 80), (100 + side * 36, base - 116),
                    (100 + side * 46, base - 112), (100 + side * 50, base - 84), (100 + side * 58, base - 78), (100 + side * 56, base - 56),
                    (100 + side * 62, base - 48), (100 + side * 54, base - 28), (100 + side * 56, base - 18), (100 + side * 36, base - 4)]
            s.path(_p(wing), fill=colour if side < 0 else metal, stroke=INK, width=1.8)
            for k in range(3):
                y = base - 30 - 24 * k
                s.path(f"M{f_(100 + side * 14)} {f_(y + 10)}L{f_(100 + side * 46)} {f_(y)}", stroke=INK, width=0.9, opacity=0.7)
    elif kind == "horns":  # two horns curving out, each halved in the tinctures
        for side in (-1, 1):
            outer = [(100 + side * 26, base), (100 + side * 40, base - 50), (100 + side * 64, base - 96), (100 + side * 82, base - 112)]
            inner = [(100 + side * 70, base - 104), (100 + side * 40, base - 78), (100 + side * 14, base - 40), (100 + side * 4, base)]
            d = smooth(outer) + "L" + smooth(inner)[1:] + "Z"
            s.path(d, fill=colour if side < 0 else metal, stroke=INK, width=1.8)
            s.path(smooth([(100 + side * 15, base), (100 + side * 27, base - 46), (100 + side * 52, base - 88), (100 + side * 76, base - 108)]),
                   stroke=metal if side < 0 else colour, width=9)
            s.path(f"M{f_(100 + side * 82)} {f_(base - 112)}L{f_(100 + side * 74)} {f_(base - 106)}", stroke=INK, width=2)
    elif kind == "charge":
        draw_charge(s, charge_kind, variant, 100, base - 52, 104)


# --- Supporters -------------------------------------------------------------------------------

# A beast rampant facing right, its hind feet at y 0, about 230 high, its
# rump near x 0 (in the frame of the left supporter).
BODY = [(46, -196), (34, -176), (22, -150), (12, -118), (6, -88), (10, -66), (4, -44), (-4, -18), (-10, -2), (14, 0), (18, -10), (20, -30),
        (28, -40), (36, -28), (50, -10), (60, 0), (80, 0), (74, -10), (60, -30), (50, -58), (44, -80), (48, -100), (58, -118),
        (78, -122), (100, -116), (108, -122), (102, -130), (82, -138), (66, -136), (72, -150), (94, -164), (110, -164), (112, -172),
        (98, -178), (76, -176), (64, -188)]
TAILS = {"lions": [(8, -70), (-18, -90), (-28, -130), (-16, -160), (-26, -176)],
         "wolves": [(8, -70), (-18, -66), (-36, -76), (-48, -96)],
         "bears": [(8, -72), (-4, -76)],
         "stags": [(8, -80), (-2, -88)]}


def supporters(s, kind):
    """Two beasts rampant either side of the shield, on a grassy mound."""
    s.path(smooth([(-164, 300), (-140, 262), (-40, 248), (100, 244), (240, 248), (340, 262), (364, 300)]) + "Z", fill="#5f8a3c", stroke=INK, width=2)
    s.path("".join(f"M{x} {256 + 4 * math.sin(x)}l-3 -9M{x + 6} {254 + 4 * math.cos(x)}l2 -8" for x in range(-140, 344, 22)),
           stroke="#3d6426", width=1.6)
    fill, edge = BEAST_COLOURS[kind]
    head_kind, head_variant = HEADS[kind]
    for side in (-1, 1):
        foot_x = -128 if side < 0 else 328  # where its hind feet stand; it faces the shield

        def at(points):
            return [(foot_x - side * x * 1.3, 256 + y) for x, y in points]
        tail = TAILS[kind]
        s.path(smooth(at(tail)), stroke=INK, width=9 if kind != "lions" else 6)
        s.path(smooth(at(tail)), stroke=fill, width=6.4 if kind != "lions" else 3.6)
        if kind == "lions":  # the tuft
            x, y = at(tail)[-1]
            s.path(smooth([(x, y + 6), (x - 8 * side, y - 6), (x + 2 * side, y - 14), (x + 8 * side, y - 2)], True), fill=fill, stroke=INK, width=1.4)
        s.path(smooth(at(BODY), True), fill=fill, stroke=INK, width=2.2)
        # Claws, the line of the far legs, shading.
        s.path(smooth(at([(34, -120), (40, -96), (36, -70)])), stroke=edge, width=1.4, opacity=0.7)
        s.path(smooth(at([(24, -38), (26, -18), (40, -6)])), stroke=edge, width=1.2, opacity=0.7)
        for x, y in ((112, -168), (108, -124), (80, 0), (14, 0)):
            px, py = at([(x, y)])[0]
            s.path(f"M{f_(px)} {f_(py)}l{f_(-side * 5)} -2", stroke=INK, width=1.6)
        # The head, from the charges, turned to face the shield.
        hx, hy = at([(62, -204)])[0]
        for role, d, width in moved(DRAWINGS[head_kind](head_variant), hx, hy, 1.05, 0, side < 0):
            if role == "f":
                s.path(d, fill=fill, stroke=INK, width=1.8)
            elif role == "l":
                s.path(d, stroke=edge, width=max(0.6, width))
            elif role == "d":
                s.path(d, fill="#151210")
            elif role in ("w",):
                s.path(d, fill="#f4f1e8", stroke=INK, width=1)
            elif role == "b":
                s.path(d, stroke=INK, width=width + 3)
                s.path(d, stroke=mix(fill, "#d8c7a0", 0.4), width=width)
            elif role.startswith("s#"):
                s.path(d, stroke=role[1:], width=width)
            else:
                s.path(d, fill=role, stroke=INK, width=1)

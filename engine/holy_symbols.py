"""The holy symbols of the portraits: one emblem for each deity of the SRD data,
after its "symbol" (rules/data/srd/deities.json), worn as a pendant. Pure
Python, no Django; see docs/generator-design.md, "Looks and portraits".

Every emblem is drawn in its own frame: the chain holds it at (0, 0), it
reaches about 14 to each side and 30 down. draw() moves it to its place on the
portrait; the PDF's drawing (world/portrait_image.py) knows no transforms, so
the numbers themselves are moved. A deity without an emblem of its own (one
added in the rules editor) gets the plain sun disc.
"""
import math
import re

from .drawing import f_, mix, tint

RED, BLACK, GOLD, FIRE, EMBER = "#a3202a", "#1b1820", "#d7a93a", "#d8661f", "#f2b23c"


def _circle(x, y, r):
    arc = f"A{f_(r)} {f_(r)} 0 0 0 "
    return f"M{f_(x - r)} {f_(y)}{arc}{f_(x)} {f_(y + r)}{arc}{f_(x + r)} {f_(y)}{arc}{f_(x)} {f_(y - r)}{arc}{f_(x - r)} {f_(y)}Z"


def _star(x, y, points, out, inner, turn=0.0):
    corners = [(x + math.sin(turn + k * math.pi / points) * (out if k % 2 == 0 else inner), y - math.cos(turn + k * math.pi / points) * (out if k % 2 == 0 else inner))
               for k in range(2 * points)]
    return "M" + "L".join(f"{f_(a)} {f_(b)}" for a, b in corners) + "Z"


def _skull(x, y, k=1.0, wide=1.0):
    """A skull whose crown is at x, y: (bone, holes, teeth)."""
    def p(a, b):
        return f"{f_(x + a * k * wide)} {f_(y + b * k)}"
    bone = (f"M{p(-10, 11)}Q{p(-11, 0)} {p(0, 0)}Q{p(11, 0)} {p(10, 11)}Q{p(10, 15)} {p(7, 16)}L{p(7, 20)}L{p(-7, 20)}L{p(-7, 16)}Q{p(-10, 15)} {p(-10, 11)}Z")
    holes = _circle(x - 4 * k * wide, y + 10 * k, 2.8 * k) + _circle(x + 4 * k * wide, y + 10 * k, 2.8 * k) + f"M{p(0, 13)}L{p(-1.6, 16.5)}L{p(1.6, 16.5)}Z"
    teeth = "".join(f"M{p(a, 17.5)}L{p(a, 20)}" for a in (-4.5, -1.5, 1.5, 4.5))
    return bone, holes, teeth


def _fist(x, y, k=1.0):
    """A fist seen from the knuckles, its middle at x, y: (outline, lines)."""
    def p(a, b):
        return f"{f_(x + a * k)} {f_(y + b * k)}"
    outline = f"M{p(-8, -4)}Q{p(-8, -8)} {p(-4, -8)}L{p(5, -8)}Q{p(8, -8)} {p(8, -4)}L{p(8, 4)}Q{p(8, 7)} {p(4, 7)}L{p(-5, 7)}Q{p(-8, 7)} {p(-8, 3)}Z"
    lines = "".join(f"M{p(a, -8)}L{p(a, -1)}" for a in (-4, 0, 4)) + f"M{p(-8, 1)}Q{p(-2, -1.5)} {p(4, 2)}"
    return outline, lines


def _eye(x, y, wide, high, iris, pupil_slit=False):
    """(white, iris, pupil) of an almond eye."""
    white = f"M{f_(x - wide)} {f_(y)}Q{f_(x)} {f_(y - high)} {f_(x + wide)} {f_(y)}Q{f_(x)} {f_(y + high)} {f_(x - wide)} {f_(y)}Z"
    r = high * 0.55
    pupil = (f"M{f_(x)} {f_(y - r * 0.95)}Q{f_(x + r * 0.35)} {f_(y)} {f_(x)} {f_(y + r * 0.95)}Q{f_(x - r * 0.35)} {f_(y)} {f_(x)} {f_(y - r * 0.95)}Z"
             if pupil_slit else _circle(x, y, r * 0.45))
    return white, _circle(x, y, r), pupil


def _flame(x, bottom, wide, high):
    """Tongues of fire standing on a line."""
    def p(a, b):
        return f"{f_(x + a * wide)} {f_(bottom - b * high)}"
    return (f"M{p(-1, 0)}Q{p(-1.3, 0.5)} {p(-0.8, 0.85)}Q{p(-0.7, 0.55)} {p(-0.45, 0.65)}Q{p(-0.6, 1.05)} {p(-0.1, 1.2)}Q{p(-0.05, 0.85)} {p(0.12, 0.9)}"
            f"Q{p(0.3, 1.15)} {p(0.55, 1.1)}Q{p(0.45, 0.8)} {p(0.7, 0.7)}Q{p(0.95, 0.85)} {p(1, 0.95)}Q{p(1.3, 0.45)} {p(1, 0)}Z")


# Each emblem: (path, fill, stroke, width) in its own frame. m is the metal,
# e its edge, g engraving, w a gleam.
def _emblem(slug, m):
    e, g, w = tint(m, 0.32), tint(m, 0.5), mix(m, "#ffffff", 0.55)
    if slug == "aasterinian":  # a grinning dragon's head
        return [("M-12 18Q-10 8 -2 8Q6 8 13 13Q14 16 11 17L4 17Q8 19 11 20Q9 24 2 23Q-6 26 -11 22Z", m, e, 1.2),
                ("M-6 9Q-12 3 -14 5Q-11 8 -9 12Z", m, e, 1), ("M-12 17L-15 15L-13 19L-15 22L-11 22", None, e, 1),
                (_circle(-1, 12.5, 1.7), BLACK, None, 0), ("M-4 10Q-1 8 2 10", None, e, 1), ("M4 17L5 19L6 17L7 19.5L8 17L9 20L10 17", None, e, 0.8),
                (_circle(11, 14, 0.8), e, None, 0), ("M-9 14Q-6 11 -3 13", None, w, 0.9)]
    if slug == "afflux":  # a scarlet droplet
        return [("M0 3Q-10 16 -9 22Q-7 30 0 30Q7 30 9 22Q10 16 0 3Z", m, e, 1.2), ("M0 7Q-7 18 -6.5 22Q-5 27 0 27Q5 27 6.5 22Q7 18 0 7Z", "#b3172b", "#5c0a14", 0.8),
                ("M-3 18Q-4 23 -1 25", None, "#ffffff", 1.2)]
    if slug == "astilabor":  # a twelve-faceted gem
        rim = "M" + "L".join(f"{f_(math.sin(k * math.tau / 12) * 13)} {f_(16 - math.cos(k * math.tau / 12) * 13)}" for k in range(12)) + "Z"
        gem = "M" + "L".join(f"{f_(math.sin(k * math.tau / 12) * 10.5)} {f_(16 - math.cos(k * math.tau / 12) * 10.5)}" for k in range(12)) + "Z"
        inner = "M" + "L".join(f"{f_(math.sin(k * math.tau / 6) * 5)} {f_(16 - math.cos(k * math.tau / 6) * 5)}" for k in range(6)) + "Z"
        facets = "".join(f"M{f_(math.sin(k * math.tau / 12) * 10.5)} {f_(16 - math.cos(k * math.tau / 12) * 10.5)}L{f_(math.sin(k // 2 * math.tau / 6) * 5)} {f_(16 - math.cos(k // 2 * math.tau / 6) * 5)}"
                         for k in range(12))
        return [(rim, m, e, 1.2), (gem, "#8fbcd4", "#2f5f7a", 0.8), (facets + inner, None, "#d9eef8", 0.7), ("M-5 9L-2 8", None, "#ffffff", 1.4)]
    if slug == "bahamut":  # a star above a milky nebula
        return [(_circle(0, 17, 13), m, e, 1.2), (_circle(0, 17, 10.5), "#243052", None, 0),
                ("M-7 21Q-2 16 4 19Q8 22 3 25Q-3 27 -6 23Q-3 22 0 23Q3 22 1 20Q-3 19 -7 21Z", "#e8eef5", None, 0),
                ("M-8 24Q0 19 8 22", None, "#c9d6e6", 0.8), (_star(0, 12.5, 5, 5, 2), w, e, 0.6)]
    if slug == "boccob":  # an eye on a pedestal inside a pentagon
        pentagon = "M" + "L".join(f"{f_(math.sin(k * math.tau / 5) * 14)} {f_(17 - math.cos(k * math.tau / 5) * 14)}" for k in range(5)) + "Z"
        white, iris, pupil = _eye(0, 15, 6.5, 6, "#5a3d7a")
        return [(pentagon, m, e, 1.3), (pentagon.replace("14)", "11)"), None, g, 0.8), ("M-3.5 25L3.5 25L2 22L2 19.5L-2 19.5L-2 22Z", e, None, 0),
                (white, "#f2eee6", e, 0.9), (iris, "#5a3d7a", None, 0), (pupil, BLACK, None, 0)]
    if slug == "chronepsis":  # an unblinking draconic eye
        white, iris, pupil = _eye(0, 16, 13.5, 12, "#c8962e", True)
        return [(white, m, e, 1.3), (iris, "#c8962e", "#6e4b10", 0.9), (pupil, BLACK, None, 0), ("M-9 12Q-5 8 0 8.5", None, w, 1)]
    if slug == "corellon-larethian":  # a crescent moon
        return [("M5 3Q-14 7 -11 20Q-6 31 10 28Q-4 26 -4 16Q-4 7 5 3Z", m, e, 1.2), ("M-6 11Q-8 17 -6 22", None, w, 1.2)]
    if slug == "doresain":  # a ghoul's skull
        bone, holes, teeth = _skull(0, 3, 1.05, 0.85)
        return [(bone, "#e3dccb", e, 1), (holes, BLACK, None, 0), (teeth, None, e, 0.8), ("M-4.5 23.5L-3.6 30L-2.6 23.5ZM2.6 23.5L3.6 30L4.5 23.5Z", "#e3dccb", e, 0.7),
                ("M-8 6L-12 2L-9 9ZM8 6L12 2L9 9Z", "#e3dccb", e, 0.7)]
    if slug == "ehlonna":  # a rearing unicorn
        return [(_circle(0, 17, 13), m, e, 1.2),
                ("M6 29Q5 21 7 16Q5 12 1 12Q-4 12 -8 16Q-10 18 -8 20Q-5 20 -3 18Q-1 21 -2 29Z", "#f2eee6", e, 0.9),
                ("M0 12L-8 3L2 11Z", GOLD, e, 0.6), ("M3 12L5 7.5L6 13Z", "#f2eee6", e, 0.6),
                ("M5 13Q9 17 8 23M7 13Q11 18 10 24", None, g, 1.2), (_circle(-2.5, 15, 0.9), BLACK, None, 0)]
    if slug == "erythnul":  # a mask, half demon, half boar
        return [("M-11 6Q0 2 11 6Q12 18 6 26Q0 30 -6 26Q-12 18 -11 6Z", m, e, 1.2), ("M-9 7Q-15 2 -13 -1Q-11 4 -6 6Z", m, e, 0.9),
                ("M0 3V29", None, e, 0.9), ("M-9 12L-3 14L-8 15Z", RED, None, 0), ("M-7 21Q-4 23 -1 21", None, e, 1),
                (_circle(5, 12.5, 1.3), BLACK, None, 0), (_circle(5, 20, 3.4), tint(m, 0.8), e, 0.9), (_circle(4, 20, 0.7) + _circle(6.2, 20, 0.7), BLACK, None, 0),
                ("M7 23Q11 23 11 17Q10 21 7 21Z", "#efe6cf", e, 0.6)]
    if slug == "evening-glory":  # an open hand pierced by a heart-shaped hole
        return [("M-7 30L-8 18L-11 12Q-12 10 -10 10L-6 14L-7 6Q-7 4 -5 4L-4 12L-3 4Q-2 2 0 3L0 12L2 5Q3 3 5 4L4 13L7 9Q9 8 9 10L7 19L6 30Z", m, e, 1),
                ("M0 26Q-5 22 -4.5 19Q-3.5 16.5 0 18.5Q3.5 16.5 4.5 19Q5 22 0 26Z", "#2a1e18", e, 0.8)]
    if slug == "falazure":  # a draconic skull
        return [("M-9 10Q-9 3 0 3Q9 3 9 10Q8 16 5 20L4 28Q0 30 -4 28L-5 20Q-8 16 -9 10Z", "#e3dccb", e, 1),
                ("M-8 7Q-15 6 -14 16Q-12 10 -8 10ZM8 7Q15 6 14 16Q12 10 8 10Z", "#e3dccb", e, 0.8),
                ("M-6.5 10L-1.5 12L-5.5 14ZM6.5 10L1.5 12L5.5 14Z", BLACK, None, 0), (_circle(-1.5, 26, 0.8) + _circle(1.5, 26, 0.8), BLACK, None, 0),
                ("M-4 21L-3 23M4 21L3 23M-2 22V24M2 22V24", None, e, 0.7)]
    if slug == "fharlanghn":  # a disc with a curved line and an upturned crescent above
        return [(_circle(0, 17, 13), m, e, 1.2), ("M-12 20Q0 14 12 20", None, e, 1.6), ("M-7 8Q0 19 7 8Q0 14 -7 8Z", e, None, 0), ("M-8 11Q-6 7 -3 6", None, w, 1)]
    if slug == "garl-glittergold":  # a gold nugget
        return [("M-10 16Q-12 8 -5 6Q-2 3 3 5Q10 4 11 11Q14 17 9 22Q5 28 -2 26Q-10 27 -10 21Z", GOLD, "#6e5214", 1.1),
                ("M-5 10Q-1 8 3 10M2 16Q6 17 7 21M-6 19Q-3 22 0 21", None, "#9c7422", 0.9), ("M-6 9Q-4 7 -1 7", None, "#fff1c4", 1.3)]
    if slug == "garyx":  # a reptilian eye over a flame
        white, iris, pupil = _eye(0, 9, 9, 7, "#e0b030", True)
        return [(_flame(0, 30, 9, 15), FIRE, "#7a2a0a", 0.8), (_flame(0, 30, 5, 9), EMBER, None, 0), (white, m, e, 1), (iris, "#e0b030", None, 0), (pupil, BLACK, None, 0)]
    if slug == "gruumsh":  # an empty eye socket
        return [("M-13 16Q0 4 13 16Q0 28 -13 16Z", m, e, 1.3), ("M-7 16Q0 9 7 16Q0 23 -7 16Z", "#1a1414", None, 0), ("M2 3L-1 29", None, RED, 1.4)]
    if slug == "heironeous":  # a fist holding a lightning bolt
        outline, lines = _fist(0, 16)
        return [("M6 1L-3 13L2 13L-6 30L9 14L4 14L11 1Z", GOLD, "#6e5214", 0.9), (outline, m, e, 1.1), (lines, None, e, 0.8)]
    if slug == "hextor":  # a fist holding six red arrows
        outline, lines = _fist(0, 10, 0.85)
        arrows = []
        for k in range(6):
            a = math.radians(55 + k * 14)
            x, y = math.cos(a) * 19, 10 + math.sin(a) * 19
            arrows += [(f"M0 10L{f_(x)} {f_(y)}", None, tint(RED, 0.8), 1.2),
                       (f"M{f_(x)} {f_(y)}L{f_(x - math.cos(a) * 4 - math.sin(a) * 2)} {f_(y - math.sin(a) * 4 + math.cos(a) * 2)}L{f_(x - math.cos(a) * 4 + math.sin(a) * 2)} {f_(y - math.sin(a) * 4 - math.cos(a) * 2)}Z", RED, None, 0)]
        return arrows + [(outline, m, e, 1.1), (lines, None, e, 0.8)]
    if slug == "hlal":  # an open book
        return [("M0 9Q-7 5 -14 8L-14 25Q-7 22 0 26Q7 22 14 25L14 8Q7 5 0 9Z", m, e, 1.2), ("M0 9V26", None, e, 1),
                ("M-11 12Q-6 10 -3 12M-11 15Q-6 13 -3 15M-11 18Q-6 16 -3 18M3 12Q6 10 11 12M3 15Q6 13 11 15M3 18Q6 16 11 18", None, g, 0.8)]
    if slug == "ilsensine":  # a brain with two tentacles
        return [("M-3 18Q-6 23 -3 26Q0 29 -3 31M3 18Q6 23 3 26Q0 29 3 31", None, e, 3.2), ("M-3 18Q-6 23 -3 26Q0 29 -3 31M3 18Q6 23 3 26Q0 29 3 31", None, m, 1.8),
                ("M-11 12Q-12 4 -4 4Q0 2 4 4Q12 4 11 12Q11 19 3 19L-3 19Q-11 19 -11 12Z", m, e, 1.2),
                ("M0 4V19M-8 8Q-4 10 -7 13Q-4 15 -8 17M8 8Q4 10 7 13Q4 15 8 17M-4 6Q-2 9 -4 12M4 6Q2 9 4 12", None, g, 0.8)]
    if slug == "io":  # a disc of many metals
        out = [(_circle(0, 17, 13), m, e, 1.2)]
        for k, metal in enumerate(("#c79d3d", "#a9adb0", "#a65c3a", "#96683a", "#cfc06a")):
            a, b = k * math.tau / 5, (k + 1) * math.tau / 5
            out.append((f"M0 17L{f_(math.sin(a) * 11)} {f_(17 - math.cos(a) * 11)}A11 11 0 0 1 {f_(math.sin(b) * 11)} {f_(17 - math.cos(b) * 11)}Z", metal, tint(metal, 0.45), 0.6))
        return out + [(_circle(0, 17, 3), m, e, 0.8)]
    if slug == "kord":  # a star of spears and maces
        out = []
        for k in range(8):
            a = k * math.tau / 8
            far = 13 if k % 2 == 0 else 10
            x, y = math.sin(a) * far, 17 - math.cos(a) * far
            out.append((f"M0 17L{f_(x)} {f_(y)}", None, e, 2.4))
            out.append((f"M0 17L{f_(x)} {f_(y)}", None, m, 1.2))
            if k % 2 == 0:
                tip = (math.sin(a) * (far + 1), 17 - math.cos(a) * (far + 1))
                side = (math.cos(a) * 2.5, math.sin(a) * 2.5)
                base = (math.sin(a) * (far - 4), 17 - math.cos(a) * (far - 4))
                out.append((f"M{f_(tip[0])} {f_(tip[1])}L{f_(base[0] + side[0])} {f_(base[1] + side[1])}L{f_(base[0] - side[0])} {f_(base[1] - side[1])}Z", m, e, 0.8))
            else:
                out.append((_circle(x, y, 2.6), m, e, 0.8))
        return out + [(_circle(0, 17, 3), m, e, 0.9)]
    if slug == "kurtulmak":  # a gnome's skull
        bone, holes, teeth = _skull(0, 4, 1.05, 1.1)
        return [(bone, "#e3dccb", e, 1), (holes, BLACK, None, 0), ("M0 14L-3 20L3 20Z", BLACK, None, 0), (teeth, None, e, 0.8), ("M3 4L5 8L3 11", None, e, 0.8)]
    if slug == "lendys":  # a sword balanced on a needle's point
        return [("M-1 30L1 30L0 17Z", m, e, 0.7), ("M-5 30H5", None, e, 2), ("M-14 15L6 14L6 16Z", m, e, 0.9), ("M6 11V19", None, e, 2.6),
                ("M6 15H11", None, tint(m, 0.6), 2.2), (_circle(12, 15, 1.6), m, e, 0.7), ("M-10 15H3", None, w, 0.6)]
    if slug == "lolth":  # a black spider with a drow woman's head
        legs = "".join(f"M{side * 3} {y}Q{side * 11} {y - 6 + 2 * k} {side * 13} {y + 3 + 2 * k}" for side in (-1, 1) for k, y in enumerate((16, 18, 20, 22)))
        return [(legs, None, BLACK, 1.3), (_circle(0, 22, 6.5), BLACK, m, 0.9), (_circle(0, 15, 3.5), BLACK, m, 0.7), (_circle(0, 9, 4), "#3a3246", m, 0.8),
                ("M-4 8Q-5 13 -6 15M4 8Q5 13 6 15M-4 7Q0 3 4 7", None, "#e9e6ef", 1.1), (_circle(-1.5, 9.5, 0.6) + _circle(1.5, 9.5, 0.6), RED, None, 0)]
    if slug == "moradin":  # a hammer and anvil
        return [("M-12 20L12 20Q14 20 13 22L8 22L6 25L9 29L-9 29L-6 25L-8 22L-12 22Q-14 21 -12 20Z", m, e, 1.1),
                ("M4 4L-4 17", None, "#5a3d22", 2.4), ("M-1 2L10 8L8 11L-3 5Z", m, e, 1), ("M-9 21H10", None, w, 0.8)]
    if slug == "nerull":  # a skull and scythe
        bone, holes, teeth = _skull(0, 12, 0.8)
        return [("M-12 30L10 2", None, "#4a3420", 2.2), ("M10 2Q-2 -2 -13 7Q-2 2 8 5Z", m, e, 0.9), (bone, "#e3dccb", e, 0.9), (holes, BLACK, None, 0),
                (teeth, None, e, 0.7)]
    if slug == "obad-hai":  # a mask of oak leaves and acorns
        leaves = [("leaf", x, y, size, turn) for x, y, size, turn in (
            (-9, 6, 6, 2.4), (9, 6, 6, -2.4), (-11, 13, 6, 1.6), (11, 13, 6, -1.6), (-8, 21, 5.5, 0.9), (8, 21, 5.5, -0.9), (0, 3, 5, 3.14))]
        return leaves + [("M-9 7Q0 3 9 7Q10 19 0 27Q-10 19 -9 7Z", m, e, 1.1), ("M-7 12Q-4 10 -2 12Q-4 14 -7 12ZM7 12Q4 10 2 12Q4 14 7 12Z", BLACK, None, 0),
                         ("M-3 21Q0 23 3 21", None, e, 1), (_circle(-4, 28, 2.2) + _circle(4, 28, 2.2), "#8a5a2b", "#3f2814", 0.7),
                         ("M-6 27Q-4 25 -2 27M2 27Q4 25 6 27", None, "#5a3d22", 1.6)]
    if slug == "olidammara":  # a laughing mask
        return [("M-11 6Q0 2 11 6Q12 20 0 29Q-12 20 -11 6Z", m, e, 1.2), ("M-8 13Q-5 9 -2 13Q-5 11 -8 13ZM8 13Q5 9 2 13Q5 11 8 13Z", BLACK, None, 0),
                ("M-7 18Q0 28 7 18Q0 21 -7 18Z", BLACK, None, 0), ("M-10 16Q-11 19 -8 20M10 16Q11 19 8 20", None, e, 0.8), ("M-8 8Q-4 5 0 5", None, w, 1)]
    if slug == "orcus":  # a skull-headed rod
        bone, holes, teeth = _skull(0, 3, 0.65)
        return [("M0 15V29", None, e, 3), ("M0 15V29", None, m, 1.7), (_circle(0, 29, 1.8), m, e, 0.7),
                ("M-6 5Q-12 3 -11 9Q-10 12 -7 10ZM6 5Q12 3 11 9Q10 12 7 10Z", m, e, 0.8), (bone, "#e3dccb", e, 0.9), (holes, BLACK, None, 0), (teeth, None, e, 0.6)]
    if slug == "pelor":  # a sun with a face
        rays = _star(0, 17, 12, 14, 8.5)
        return [(rays, GOLD if m != "#7a5634" else m, e, 1), (_circle(0, 17, 9), m, e, 1.1), ("M-5 15Q-3.5 13.5 -2 15M2 15Q3.5 13.5 5 15", None, e, 1),
                ("M-3.5 20Q0 23 3.5 20", None, e, 1), ("M0 15.5L-0.8 18.5L0.8 18.5", None, e, 0.8), ("M-6 12Q-4 9.5 -1 9", None, w, 1)]
    if slug == "st-cuthbert":  # a starburst studded with a ruby
        return [(_star(0, 17, 8, 14, 5), m, e, 1), (_star(0, 17, 8, 9, 4, math.pi / 8), mix(m, "#ffffff", 0.25), e, 0.7), (_circle(0, 17, 4), "#8c2232", "#4a0f18", 0.9),
                (_circle(-1.3, 15.7, 1.1), "#ffffff", None, 0)]
    if slug == "tamara":  # a seven-pointed star on a field of black
        return [(_circle(0, 17, 13), BLACK, m, 1.8), (_star(0, 17, 7, 10, 4.2), m, e, 0.8)]
    if slug == "tiamat":  # a dragon with five heads
        out = [("M-8 30Q-9 22 0 21Q9 22 8 30Z", m, e, 1)]
        for k, colour in enumerate(("#e9e6ef", "#2a2a2e", "#3f8a3a", "#2f5f9a", "#b3262a")):
            a = math.radians(-150 + k * 30)
            x, y = math.cos(a) * 13, 22 + math.sin(a) * 15
            out += [(f"M0 23Q{f_(x * 0.4)} {f_(y + 6)} {f_(x)} {f_(y)}", None, tint(colour, 0.5), 3), (f"M0 23Q{f_(x * 0.4)} {f_(y + 6)} {f_(x)} {f_(y)}", None, colour, 2),
                    (f"M{f_(x - 2.4)} {f_(y)}A2.4 2 0 1 1 {f_(x + 2.4)} {f_(y)}A2.4 2 0 1 1 {f_(x - 2.4)} {f_(y)}Z", colour, tint(colour, 0.45), 0.6)]
        return out
    if slug == "vecna":  # a left hand clutching an eye
        white, iris, pupil = _eye(0, 16, 7, 7, "#7a2a20")
        return [("M-8 30L-9 20Q-11 14 -8 12Q-6 15 -6 18L-4 30Z", m, e, 1), (_circle(0, 16, 6.5), "#efe6cf", e, 0.8), (iris, "#7a2a20", None, 0), (pupil, BLACK, None, 0),
                ("M-5 10Q2 4 7 10Q9 12 7 13Q4 9 -2 12ZM-4 23Q3 25 8 20Q9 18 7 18Q3 22 -3 20Z", m, e, 0.9), ("M6 30Q9 22 8 16", None, e, 2.8), ("M6 30Q9 22 8 16", None, m, 1.6)]
    if slug == "wee-jas":  # a red skull wreathed in flame
        bone, holes, teeth = _skull(0, 6, 0.95)
        return [(_flame(0, 30, 13, 25), FIRE, "#7a2a0a", 0.8), (_flame(0, 30, 9, 22), EMBER, None, 0), (bone, RED, "#4a0f12", 1), (holes, BLACK, None, 0),
                (teeth, None, "#4a0f12", 0.8)]
    if slug == "yondalla":  # a shield bearing a cornucopia
        return [("M-12 4L12 4L12 14Q12 24 0 30Q-12 24 -12 14Z", m, e, 1.2), ("M-9 7L9 7L9 14Q9 22 0 26.5Q-9 22 -9 14Z", None, g, 0.7),
                ("M-6 10Q-6 19 3 21Q7 21 7 17Q2 18 -1 14Q-3 11 -6 10Z", GOLD, "#6e5214", 0.7), (_circle(6, 16, 1.6) + _circle(8, 19, 1.4), RED, None, 0),
                (_circle(5, 13.5, 1.3), "#3f8a3a", None, 0)]
    if slug == "zuoken":  # a striking fist
        outline, lines = _fist(2, 16)
        return [("M-14 10H-8M-15 16H-8M-14 22H-8", None, e, 1.3), (outline, m, e, 1.1), (lines, None, e, 0.8)]
    # The plain sun disc of a holy symbol without a known deity.
    rays = "".join(f"M{f_(math.cos(a) * 3)} {f_(14 + math.sin(a) * 3)}L{f_(math.cos(a) * 7)} {f_(14 + math.sin(a) * 7)}" for a in (k * math.tau / 8 for k in range(8)))
    return [(_circle(0, 14, 10), m, e, 1.4), (rays, None, tint(m, 0.35), 1.3)]


SLUGS = ("aasterinian", "afflux", "astilabor", "bahamut", "boccob", "chronepsis", "corellon-larethian", "doresain", "ehlonna", "erythnul", "evening-glory",
         "falazure", "fharlanghn", "garl-glittergold", "garyx", "gruumsh", "heironeous", "hextor", "hlal", "ilsensine", "io", "kord", "kurtulmak", "lendys",
         "lolth", "moradin", "nerull", "obad-hai", "olidammara", "orcus", "pelor", "st-cuthbert", "tamara", "tiamat", "vecna", "wee-jas", "yondalla", "zuoken")

_NUMBERS = re.compile(r"[MLQCAZHV]|-?(?:\d+\.?\d*|\.\d+)")
_SIZES = {"M": 2, "L": 2, "Q": 4, "C": 6, "A": 7, "Z": 0}


def moved(d, x, y, k=1.0):
    """A path of the emblem frame (absolute M, L, Q, C, A, Z, and H and V)
    moved to x, y and grown k times."""
    out, tokens, i, command = [], _NUMBERS.findall(d), 0, ""
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            out.append(command)
            i += 1
            continue
        if command == "H":
            out.append(f_(x + float(tokens[i]) * k))
            i += 1
            continue
        if command == "V":
            out.append(f_(y + float(tokens[i]) * k))
            i += 1
            continue
        values = [float(v) for v in tokens[i:i + _SIZES[command]]]
        i += _SIZES[command]
        if command == "A":
            rx, ry, turn, large, sweep, ex, ey = values
            out.append(f"{f_(rx * k)} {f_(ry * k)} {f_(turn)} {int(large)} {int(sweep)} {f_(x + ex * k)} {f_(y + ey * k)}")
        else:
            out.append(" ".join(f"{f_(x + a * k)} {f_(y + b * k)}" for a, b in zip(values[::2], values[1::2])))
    return "".join(part if part.isalpha() else (" " + part if out_index and not out[out_index - 1].isalpha() else part)
                   for out_index, part in enumerate(out))


def draw(s, deity, metal, x, y, k=1.0):
    """The emblem of a deity (slug, or None) hung at x, y on the sheet s, of
    the metal's colour."""
    from .jewellery import leaf

    for part in _emblem(deity, metal):
        if part[0] == "leaf":
            _tag, lx, ly, size, turn = part
            leaf(s, x + lx * k, y + ly * k, size * k * 0.75, tint(metal, 0.85), turn)
            continue
        d, fill, stroke, width = part
        s.path(moved(d, x, y, k), fill=fill or "none", stroke=stroke, width=width * k)

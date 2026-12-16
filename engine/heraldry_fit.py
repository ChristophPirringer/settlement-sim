"""Room for the charges of a coat of arms (engine/heraldry.py): each charge
must lie wholly within the space it belongs to (its part of the field, the
chief, the canton, the small shield), keep clear of every line it does not
belong to (partitions, bands, the edge of the shield or its border, the
crown) and of the other charges, with a margin that grows with its size.
A charge that does not fit is centred on its place and made smaller step by
step. Pure Python.
"""
import math
import re
from functools import lru_cache

from . import holy_symbols
from .heraldry_charges import DRAWINGS

_TOKENS = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?")
_SIZES = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "A": 7, "Z": 0}


def _arc(start, rx, ry, phi, large, sweep, end, steps=10):
    """Points along an SVG arc (endpoint form), after the SVG spec."""
    (x1, y1), (x2, y2) = start, end
    if rx == 0 or ry == 0 or start == end:
        return [end]
    cos, sin = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cos * dx + sin * dy, -sin * dx + cos * dy
    rx, ry = abs(rx), abs(ry)
    grow = x1p * x1p / (rx * rx) + y1p * y1p / (ry * ry)
    if grow > 1:
        rx, ry = rx * math.sqrt(grow), ry * math.sqrt(grow)
    top = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    share = math.sqrt(max(0.0, top / (rx * rx * y1p * y1p + ry * ry * x1p * x1p)))
    if large == sweep:
        share = -share
    cxp, cyp = share * rx * y1p / ry, -share * ry * x1p / rx
    cx, cy = cos * cxp - sin * cyp + (x1 + x2) / 2, sin * cxp + cos * cyp + (y1 + y2) / 2
    a1 = math.atan2((y1p - cyp) / ry, (x1p - cxp) / rx)
    a2 = math.atan2((-y1p - cyp) / ry, (-x1p - cxp) / rx)
    turn = a2 - a1
    if sweep and turn < 0:
        turn += math.tau
    elif not sweep and turn > 0:
        turn -= math.tau
    out = []
    for k in range(1, steps + 1):
        a = a1 + turn * k / steps
        out.append((cx + rx * math.cos(a) * cos - ry * math.sin(a) * sin, cy + rx * math.cos(a) * sin + ry * math.sin(a) * cos))
    return out


def flatten(d):
    """A path's points (absolute commands only), curves sampled."""
    out, tokens, i, command = [], _TOKENS.findall(d), 0, ""
    here = start = (0.0, 0.0)
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command == "Z":
                out.append(start)
                here = start
            continue
        values = [float(v) for v in tokens[i:i + _SIZES[command]]]
        i += _SIZES[command]
        if command == "M":
            here = start = (values[0], values[1])
            out.append(here)
        elif command == "L":
            here = (values[0], values[1])
            out.append(here)
        elif command == "H":
            here = (values[0], here[1])
            out.append(here)
        elif command == "V":
            here = (here[0], values[0])
            out.append(here)
        elif command in ("C", "Q"):
            points = [here] + list(zip(values[::2], values[1::2]))
            for k in range(1, 9):
                t = k / 8
                row = points
                while len(row) > 1:
                    row = [((1 - t) * a + t * c, (1 - t) * b + t * e) for (a, b), (c, e) in zip(row, row[1:])]
                out.append(row[0])
            here = points[-1]
        elif command == "A":
            rx, ry, phi, large, sweep, x, y = values
            out += _arc(here, rx, ry, phi, int(large), int(sweep), (x, y))
            here = (x, y)
    return out


def _dense(points, step):
    """The points with more between those far apart, so that nothing can
    pass between them unseen."""
    out = []
    for a, b in zip(points, points[1:]):
        out.append(a)
        gap = math.dist(a, b)
        for k in range(1, int(gap / step)):
            out.append((a[0] + (b[0] - a[0]) * k * step / gap, a[1] + (b[1] - a[1]) * k * step / gap))
    return out + points[-1:]


@lru_cache(maxsize=None)
def charge_outline(kind, variant):
    """The outline points of a charge in its frame (100 across), and the
    widest half-stroke of its thick lines."""
    points, stroke = [], 0.0
    for role, d, width in DRAWINGS[kind](variant):
        if role in ("l", "d", "u"):
            continue
        points += _dense(flatten(d), 3.0)
        if role == "b" or role.startswith("s#"):
            stroke = max(stroke, width / 2 + 1)
    return tuple(points), stroke


@lru_cache(maxsize=None)
def emblem_outline(deity):
    """The outline points of a god's emblem, in its frame (34 high), with
    its middle where the emblem is placed."""
    points = []
    for part in holy_symbols._emblem(deity or None, "#a9adb0"):
        if part[0] == "leaf":
            _tag, x, y, size, _turn = part
            points += [(x + math.cos(a) * size * 1.3, y + math.sin(a) * size * 1.3) for a in (math.tau * k / 8 for k in range(8))]
            continue
        points += _dense(flatten(part[0]), 1.5)
    return tuple((x, y - 17) for x, y in points), 1.0


# --- Clearance --------------------------------------------------------------------------------

class Shape:
    """A polygon and its edges, for distance tests."""

    def __init__(self, points):
        self.points = list(points)
        self.edges = []
        for a, b in zip(self.points, self.points[1:] + self.points[:1]):
            self.edges.append((a, b, min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
        xs, ys = [x for x, _ in self.points], [y for _, y in self.points]
        self.box = (min(xs), min(ys), max(xs), max(ys))
        self.middle = (sum(xs) / len(xs), sum(ys) / len(ys))

    def contains(self, point):
        x, y = point
        inside = False
        for (x0, y0), (x1, y1), *_box in self.edges:
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                inside = not inside
        return inside

    def near(self, box, margin):
        """The edges within margin of a box."""
        x0, y0, x1, y1 = box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin
        return [(a, b) for a, b, ex0, ey0, ex1, ey1 in self.edges if ex1 >= x0 and ex0 <= x1 and ey1 >= y0 and ey0 <= y1]


def _far_from(points, edges, margin):
    """No point is within margin of any of the edges."""
    limit = margin * margin
    for (ax, ay), (bx, by) in edges:
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy or 1e-9
        for px, py in points:
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
            ex, ey = ax + t * dx - px, ay + t * dy - py
            if ex * ex + ey * ey < limit:
                return False
    return True


def _box(points):
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def clear(points, within=(), outside=(), margin=5.0):
    """The points lie inside every shape of within and outside every shape of
    outside, at least margin from their edges. A shape of `within` is a pair
    (shape, extra margin)."""
    box = _box(points)
    for shape, extra in within:
        if not _far_from(points, shape.near(box, margin + extra), margin + extra) or not shape.contains(points[0]):
            return False
    for shape in outside:
        b = shape.box
        if b[2] < box[0] - margin or b[0] > box[2] + margin or b[3] < box[1] - margin or b[1] > box[3] + margin:
            continue
        if not _far_from(points, shape.near(box, margin), margin) or shape.contains(points[0]):
            return False
        mx, my = shape.middle  # a shape wholly under the charge
        if box[0] < mx < box[2] and box[1] < my < box[3] and not shape.contains(points[0]):
            return False
    return True


def margin_for(size):
    """The clearance a charge keeps: more for larger ones."""
    return 3.0 + 0.05 * size


def _shrink(points, ox, oy, unit, x, y, size, within, outside, stroke, smallest):
    now = size
    while True:
        k = now / unit
        placed = [(x + (px - ox) * k, y + (py - oy) * k) for px, py in points]
        if clear(placed, within, outside, margin_for(now) + stroke * k):
            return now, placed, True
        if now <= size * smallest:
            return now, placed, False
        now *= 0.93


def place(outline, unit, x, y, size, within, outside, smallest=0.4):
    """Fit a charge (outline: points and half-stroke in a frame where size
    units span `unit`) on x, y or near it, wherever it can be largest: the
    size it gets, its frame's origin, its points as placed and whether it
    fits at all."""
    points, stroke = outline
    xs, ys = [p for p, _ in points], [q for _, q in points]
    ox, oy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    best = None
    tries = [(0.0, 0.0)] + [(math.cos(a) * r * size, math.sin(a) * r * size)
                            for r in (0.1, 0.2) for a in (math.tau * k / 8 for k in range(8))]
    for dx, dy in tries:
        got, placed, fits = _shrink(points, ox, oy, unit, x + dx, y + dy, size, within, outside, stroke, smallest)
        if fits and (best is None or got > best[0] * 1.02):
            best = (got, x + dx, y + dy, placed)
            if got >= size:  # as large as wanted: no need to look further
                break
    if best is None:
        got, placed, _fits = _shrink(points, ox, oy, unit, x, y, size, within, outside, stroke, smallest)
        k = got / unit
        return got, (x - ox * k, y - oy * k), placed, False
    got, cx, cy, placed = best
    k = got / unit
    return got, (cx - ox * k, cy - oy * k), placed, True


def apart(one, other, margin):
    """Two charges' points keep margin from each other."""
    a, b = _box(one), _box(other)
    if a[2] + margin < b[0] or b[2] + margin < a[0] or a[3] + margin < b[1] or b[3] + margin < a[1]:
        return True
    limit = margin * margin
    near = [p for p in other if a[0] - margin <= p[0] <= a[2] + margin and a[1] - margin <= p[1] <= a[3] + margin]
    return all((px - qx) ** 2 + (py - qy) ** 2 >= limit for px, py in one for qx, qy in near)

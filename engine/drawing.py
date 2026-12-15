"""Colours, paths and lines for the portraits (engine/portrait.py,
engine/jewellery.py). Pure Python."""
import math

WIDTH, HEIGHT = 400, 480
CX = 200


# --- Colours and paths --------------------------------------------------------------------

def rgb(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def hexed(rgb):
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in rgb)


def mix(one, other, share):
    return hexed([a + (b - a) * share for a, b in zip(rgb(one), rgb(other))])


def tint(colour, *factors):
    """The colour multiplied, channel by channel."""
    factors = factors * 3 if len(factors) == 1 else factors
    return hexed([v * f for v, f in zip(rgb(colour), factors)])


def f_(value):
    return f"{value:.1f}".rstrip("0").rstrip(".")


def smooth(points, closed=False):
    """A path through the points (Catmull-Rom as Bezier curves)."""
    n = len(points)
    out = [f"M{f_(points[0][0])} {f_(points[0][1])}"]
    for i in range(n if closed else n - 1):
        if closed:
            a, b, c, d = (points[(i + k) % n] for k in (-1, 0, 1, 2))
        else:
            a, b, c, d = points[max(0, i - 1)], points[i], points[i + 1], points[min(n - 1, i + 2)]
        one = (b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6)
        two = (c[0] - (d[0] - b[0]) / 6, c[1] - (d[1] - b[1]) / 6)
        out.append(f"C{f_(one[0])} {f_(one[1])} {f_(two[0])} {f_(two[1])} {f_(c[0])} {f_(c[1])}")
    return "".join(out) + ("Z" if closed else "")


def mirror(points):
    return [(2 * CX - x, y) for x, y in points]


def along(points, share):
    """The point at a share (0 to 1) of a polyline's steps."""
    at = max(0.0, min(1.0, share)) * (len(points) - 1)
    i = min(int(at), len(points) - 2)
    t = at - i
    return (points[i][0] + (points[i + 1][0] - points[i][0]) * t, points[i][1] + (points[i + 1][1] - points[i][1]) * t)


def evenly(line, count):
    """count + 1 points at equal distances along a line."""
    lengths = [math.dist(a, b) for a, b in zip(line, line[1:])]
    step, out, i, gone = sum(lengths) / count, [], 0, 0.0
    for k in range(count + 1):
        while i < len(lengths) - 1 and gone + lengths[i] < k * step:
            gone += lengths[i]
            i += 1
        t = min(1.0, (k * step - gone) / lengths[i])
        out.append((line[i][0] + (line[i + 1][0] - line[i][0]) * t, line[i][1] + (line[i + 1][1] - line[i][1]) * t))
    return out

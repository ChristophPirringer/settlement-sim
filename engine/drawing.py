"""Colours, paths and lines for the portraits (engine/portrait.py,
engine/jewellery.py). Pure Python."""
import math
import re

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


def curve(points, steps=8):
    """The points of smooth(points) (open), steps to each piece: to put
    something on the drawn line rather than between its points."""
    n, out = len(points), [points[0]]
    for i in range(n - 1):
        a, b, c, d = points[max(0, i - 1)], points[i], points[i + 1], points[min(n - 1, i + 2)]
        one = (b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6)
        two = (c[0] - (d[0] - b[0]) / 6, c[1] - (d[1] - b[1]) / 6)
        for k in range(1, steps + 1):
            t = k / steps
            u = 1 - t
            out.append(tuple(u ** 3 * b[j] + 3 * u * u * t * one[j] + 3 * u * t * t * two[j] + t ** 3 * c[j] for j in (0, 1)))
    return out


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


# --- Compact paths ------------------------------------------------------------------------

_TOKENS = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)")
_SIZES = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def _tenths(value):
    return round(float(value) * 10)


def _number(tenths):
    """-12.3, .5, 7: as short as SVG allows."""
    sign, tenths = ("-" if tenths < 0 else ""), abs(tenths)
    whole, tenth = divmod(tenths, 10)
    if not tenth:
        return f"{sign}{whole}"
    return f"{sign}{whole or ''}.{tenth}"


def compact(d):
    """The same path, shorter: relative coordinates in tenths (so no error
    adds up), no separators SVG can do without, no repeated commands. Reads
    absolute and relative commands; numbers are rounded to tenths, as f_ does."""
    tokens, i = _TOKENS.findall(d), 0
    out, last_command, last_number = [], "", ""
    x = y = start_x = start_y = 0  # in tenths

    def write(command, numbers):
        nonlocal last_command, last_number
        if command != last_command or command in "mM":
            out.append(command)
            last_number = ""
        for k, number in enumerate(numbers):
            text = _number(number) if not isinstance(number, str) else number
            if last_number and not text.startswith("-") and not (text.startswith(".") and "." in last_number):
                out.append(" ")
            out.append(text)
            last_number = text
        last_command = command

    command = "M"
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command in "Zz":
                out.append("z")
                last_command, last_number = "z", ""
                x, y = start_x, start_y
                continue
        kind, relative = command.upper(), command.islower()
        values = tokens[i:i + _SIZES[kind]]
        i += _SIZES[kind]
        if kind == "A":
            rx, ry, turn, large, sweep, ex, ey = values
            ex, ey = _tenths(ex) + (x if relative else 0), _tenths(ey) + (y if relative else 0)
            write("a", [_tenths(rx), _tenths(ry), _tenths(turn), str(int(float(large))), str(int(float(sweep))), ex - x, ey - y])
            x, y = ex, ey
        elif kind == "H":
            nx = _tenths(values[0]) + (x if relative else 0)
            write("h", [nx - x])
            x = nx
        elif kind == "V":
            ny = _tenths(values[0]) + (y if relative else 0)
            write("v", [ny - y])
            y = ny
        else:
            points = [(_tenths(a) + (x if relative else 0), _tenths(b) + (y if relative else 0)) for a, b in zip(values[::2], values[1::2])]
            if kind == "M":
                if not out:
                    out.append("M" + _number(points[0][0]) + ("" if points[0][1] < 0 else " ") + _number(points[0][1]))
                    last_command, last_number = "M", _number(points[0][1])
                else:
                    write("m", [points[0][0] - x, points[0][1] - y])
                x, y = start_x, start_y = points[0]
                command = "l" if relative else "L"
                continue
            write(kind.lower(), [v for px, py in points for v in (px - x, py - y)])
            x, y = points[-1]
    return "".join(out)


def buckle(s, line, share, width, metal="#a8904f"):
    """A buckle on a strap: a small frame across it, turned along the strap
    at share of the way along line, and its prong. Drawn as plain paths (the
    PDF portraits turn nothing)."""
    import math

    (x0, y0), (x1, y1) = along(line, max(0.0, share - 0.02)), along(line, min(1.0, share + 0.02))
    angle = math.atan2(y1 - y0, x1 - x0)
    x, y = along(line, share)
    c, n = (math.cos(angle), math.sin(angle)), (-math.sin(angle), math.cos(angle))

    def at(a, b):  # a along the strap, b across it
        return f"{f_(x + a * c[0] + b * n[0])} {f_(y + a * c[1] + b * n[1])}"

    a, b = width * 0.42, width * 0.72
    frame = f"M{at(-a, -b)}L{at(a, -b)}L{at(a, b)}L{at(-a, b)}Z"
    s.path(frame, stroke=tint(metal, 0.35), width=3.2)
    s.path(frame, stroke=metal, width=1.7)
    s.path(f"M{at(-a, 0)}L{at(a + 1.5, 0)}", stroke=tint(metal, 0.35), width=2.4)
    s.path(f"M{at(-a, 0)}L{at(a + 1.5, 0)}", stroke=mix(metal, "#fff3da", 0.3), width=1.1)

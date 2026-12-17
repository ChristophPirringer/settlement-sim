"""The portraits' SVG (engine/portrait.py) as a picture with a transparent
background, for the PDF character sheet: reportlab and pypdf cannot draw SVG.

Draws only what engine/portrait.py uses: paths, circles and ellipses with
plain or gradient fills, strokes, dashes, opacity, blur and clip paths. Every
shape becomes a mask in its own rectangle, is blurred and clipped there, and is
laid over the picture."""
import math
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

TOKENS = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)")
ARGUMENTS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "A": 7, "Z": 0}
STEPS = 6  # straight pieces per curve
# The share of each of the four points of a cubic curve at every step.
CUBIC = [((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3) for t in (k / STEPS for k in range(1, STEPS + 1))]


def _rgb(colour):
    return np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255


def _bezier(points):
    if len(points) == 4:
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = points
        return [(a * ax + b * bx + c * cx + d * dx, a * ay + b * by + c * cy + d * dy) for a, b, c, d in CUBIC]
    out = []
    for k in range(1, STEPS + 1):
        t = k / STEPS
        row = points
        while len(row) > 1:
            row = [((1 - t) * a + t * c, (1 - t) * b + t * d) for (a, b), (c, d) in zip(row, row[1:])]
        out.append(row[0])
    return out


def _arc(start, rx, ry, large, sweep, end):
    """A circular or elliptic arc without a turn, as points. A radius of 0
    makes it a straight line, as in SVG (tiny details of a coat of arms)."""
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return [end]
    dx, dy = (start[0] - end[0]) / 2 / rx, (start[1] - end[1]) / 2 / ry
    far = math.hypot(dx, dy)
    if far == 0:
        return [end]
    if far > 1:
        rx, ry, dx, dy, far = rx * far, ry * far, dx / far, dy / far, 1.0
    off = math.sqrt(max(0.0, 1 / far ** 2 - 1)) * (-1 if large == sweep else 1)
    cx, cy = off * dy, -off * dx
    first, last = math.atan2(dy - cy, dx - cx), math.atan2(-dy - cy, -dx - cx)
    turn = last - first
    if sweep and turn < 0:
        turn += math.tau
    elif not sweep and turn > 0:
        turn -= math.tau
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    return [(mx + rx * (cx + math.cos(first + turn * k / STEPS)), my + ry * (cy + math.sin(first + turn * k / STEPS))) for k in range(1, STEPS)] + [end]


def lines_of(d):
    """[(points, closed)]: the lines of a path, curves as straight pieces."""
    tokens, i, lines, command = TOKENS.findall(d), 0, [], "M"
    x = y = 0.0
    points = []
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
        kind, relative = command.upper(), command.islower()
        values = [float(v) for v in tokens[i:i + ARGUMENTS[kind]]]
        i += len(values)
        if kind == "Z":
            if points:
                lines.append((points, True))
                x, y = points[0]
            points = []
            continue
        if kind == "H":
            values = [values[0] + (x if relative else 0), y]
        elif kind == "V":
            values = [x, values[0] + (y if relative else 0)]
        elif relative and kind == "A":
            values[5:] = values[5] + x, values[6] + y
        elif relative:
            values = [v + (x, y)[k % 2] for k, v in enumerate(values)]
        end = (values[-2], values[-1])
        if kind == "M":
            if len(points) > 1:
                lines.append((points, False))
            points, command = [end], "l" if relative else "L"
        else:
            points = points or [(x, y)]
            if kind in "LHV":
                points.append(end)
            elif kind == "A":
                points += _arc((x, y), values[0], values[1], bool(values[3]), bool(values[4]), end)
            else:
                points += _bezier([(x, y)] + list(zip(values[::2], values[1::2])))
        x, y = end
    if len(points) > 1:
        lines.append((points, False))
    return lines


def _dashes(points, pattern):
    """The pieces of a line that a dash pattern (on, off) leaves."""
    out, piece, on, left = [], [points[0]], True, pattern[0]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length = math.hypot(x2 - x1, y2 - y1)
        gone = 0.0
        while length - gone > left:
            gone += left
            at = (x1 + (x2 - x1) * gone / length, y1 + (y2 - y1) * gone / length)
            if on:
                out.append(piece + [at])
            piece, on = [at], not on
            left = pattern[0] if on else pattern[1]
        left -= length - gone
        piece.append((x2, y2))
    return out + ([piece] if on and len(piece) > 1 else [])


class _Picture:
    def __init__(self, svg, scale):
        self.root = ET.fromstring(svg)
        left, top, width, height = (float(v) for v in self.root.get("viewBox").split())
        self.scale, self.left, self.top = scale, left, top
        self.width, self.height = round(width * scale), round(height * scale)
        self.pixels = np.zeros((self.height, self.width, 4), dtype=np.float32)  # colours already multiplied by alpha
        self.named = {node.get("id"): node for node in self.root.iter() if node.get("id")}
        self.masks = {}

    def at(self, points):
        return [((x - self.left) * self.scale, (y - self.top) * self.scale) for x, y in points]

    def named_by(self, reference):
        return self.named[reference[5:-1]]  # url(#name)

    def clip_mask(self, reference):
        if reference not in self.masks:
            mask = Image.new("L", (self.width, self.height))
            draw = ImageDraw.Draw(mask)
            for points, _closed in lines_of(self.named_by(reference)[0].get("d")):
                draw.polygon(self.at(points), fill=255)
            self.masks[reference] = np.asarray(mask, dtype=np.float32) / 255
        return self.masks[reference]

    def outline(self, node):
        if node.tag == "path":
            return lines_of(node.get("d"))
        x, y = float(node.get("cx")), float(node.get("cy"))
        rx, ry = (float(node.get("r")),) * 2 if node.tag == "circle" else (float(node.get("rx")), float(node.get("ry")))
        turn = re.match(r"rotate\((\S+)", node.get("transform") or "")  # always about the centre
        turn = math.radians(float(turn[1])) if turn else 0.0
        ring = [(rx * math.cos(a), ry * math.sin(a)) for a in (math.tau * k / 40 for k in range(40))]
        return [([(x + a * math.cos(turn) - b * math.sin(turn), y + a * math.sin(turn) + b * math.cos(turn)) for a, b in ring], True)]

    def draw(self, node, clips=(), opacity=1.0):
        if node.get("clip-path"):
            clips = (*clips, node.get("clip-path"))
        opacity *= float(node.get("opacity") or 1)
        if node.tag == "g":
            for child in node:
                self.draw(child, clips, opacity)
        elif node.tag in ("path", "circle", "ellipse"):
            lines = self.outline(node)
            if not lines:
                return
            if node.get("fill") not in (None, "none"):
                self.paint([(self.at(points), True) for points, _closed in lines], node.get("fill"), None, node.get("filter"), clips, opacity)
            if node.get("stroke"):
                if node.get("stroke-dasharray"):
                    pattern = [float(v) for v in node.get("stroke-dasharray").split()]
                    lines = [(piece, False) for points, closed in lines for piece in _dashes(points + points[:1] * closed, pattern)]
                self.paint([(self.at(points + points[:1] * closed), False) for points, closed in lines], node.get("stroke"),
                           float(node.get("stroke-width") or 1) * self.scale, node.get("filter"), clips, opacity)

    def paint(self, lines, colour, width, blur, clips, opacity):
        """Lay filled shapes (width None) or lines over the picture."""
        blur = float(self.named_by(blur)[0].get("stdDeviation")) * self.scale if blur else 0.0
        xs, ys = [x for points, _ in lines for x, _y in points], [y for points, _ in lines for _x, y in points]
        box = (min(xs), min(ys), max(xs), max(ys))
        room = 2 + (width or 0) / 2 + 3 * blur
        # The part of the shape's rectangle near the picture; blurred shapes reach in from outside.
        x0, y0 = int(max(-3 * blur, box[0] - room)), int(max(-3 * blur, box[1] - room))
        x1, y1 = int(min(self.width + 3 * blur, box[2] + room)) + 1, int(min(self.height + 3 * blur, box[3] + room)) + 1
        if x1 <= x0 or y1 <= y0:
            return
        mask = Image.new("L", (x1 - x0, y1 - y0))
        draw = ImageDraw.Draw(mask)
        for points, _closed in lines:
            moved = [(x - x0, y - y0) for x, y in points]
            if width is None:
                if len(moved) > 2:
                    draw.polygon(moved, fill=255)
                continue
            draw.line(moved, fill=255, width=max(1, round(width)), joint="curve" if width > 3 else None)
            if width > 4:  # round ends
                for x, y in (moved[0], moved[-1]):
                    draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=255)
        cover = np.asarray(mask, dtype=np.float32) / 255
        if width is not None and width < 1:
            opacity *= width
        if blur:
            cover = gaussian_filter(cover, blur, truncate=3)
        # Cut to the picture.
        cut_x, cut_y = max(0, -x0), max(0, -y0)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(self.width, x1), min(self.height, y1)
        if x1 <= x0 or y1 <= y0:
            return
        cover = cover[cut_y:cut_y + y1 - y0, cut_x:cut_x + x1 - x0] * opacity
        for clip in clips:
            cover = cover * self.clip_mask(clip)[y0:y1, x0:x1]
        paint = self.gradient(colour, box, x0, y0, x1, y1) if colour.startswith("url") else _rgb(colour)
        part = self.pixels[y0:y1, x0:x1]
        part *= (1 - cover)[..., None]
        part[..., :3] += paint * cover[..., None]
        part[..., 3] += cover

    def gradient(self, reference, box, x0, y0, x1, y1):
        """The colours of a gradient over a rectangle; its numbers are shares
        of the shape's box."""
        node = self.named_by(reference)
        u = ((np.arange(x0, x1, dtype=np.float32) - box[0]) / max(1e-6, box[2] - box[0]))[None, :]
        v = ((np.arange(y0, y1, dtype=np.float32) - box[1]) / max(1e-6, box[3] - box[1]))[:, None]
        if node.tag == "linearGradient":
            a, b, c, d = (float(node.get(key)) for key in ("x1", "y1", "x2", "y2"))
            share = ((u - a) * (c - a) + (v - b) * (d - b)) / ((c - a) ** 2 + (d - b) ** 2)
        else:
            share = np.hypot(u - float(node.get("cx")), v - float(node.get("cy"))) / float(node.get("r"))
        stops = [(float(stop.get("offset")), _rgb(stop.get("stop-color"))) for stop in node]
        offsets = [offset for offset, _colour in stops]
        return np.stack([np.interp(share, offsets, [colour[k] for _offset, colour in stops]) for k in range(3)], axis=-1)


def picture_of(svg, height=720):
    """A PIL picture (RGBA) of a portrait drawn without its background, so many
    pixels high before the empty rows above the head are cut off."""
    svg = svg.replace(' xmlns="http://www.w3.org/2000/svg"', "", 1)
    drawing = _Picture(svg, 2 * height / 480)  # twice as large, for smooth edges
    for node in drawing.root:
        if node.tag != "defs":
            drawing.draw(node)
    # Averaged with the colours still multiplied by alpha, so edges stay clean.
    full = drawing.pixels
    full = full[:full.shape[0] // 2 * 2, :full.shape[1] // 2 * 2]
    small = (full[::2, ::2] + full[1::2, ::2] + full[::2, 1::2] + full[1::2, 1::2]) / 4
    alpha = small[..., 3:]
    small[..., :3] = np.where(alpha > 0.002, small[..., :3] / np.maximum(alpha, 0.002), 0)
    picture = Image.fromarray((np.clip(small, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    rows = np.nonzero((small[..., 3] > 0.1).any(axis=1))[0]
    return picture.crop((0, int(rows[0]) if len(rows) else 0, picture.width, picture.height))

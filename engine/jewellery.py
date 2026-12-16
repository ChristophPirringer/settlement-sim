"""The jewellery of the portraits: what someone wears, how it is drawn and its
words. Pure Python, no Django; see docs/generator-design.md, "Looks and
portraits".

A piece is {"slot": "necklace", "earrings" or "brooch", "kind", "metal",
"stone", "pendant", "strands", "colours"}; which keys count depends on the kind. engine/looks.py
asks for them with choose(), engine/portrait.py lays necklaces with the
garment (draw_necklaces) and the rest afterwards.
"""
import math

from . import holy_symbols
from .drawing import CX, along, evenly, f_, mirror, mix, smooth, tint

METALS = {"gold": "#c79d3d", "silver": "#a9adb0", "bronze": "#96683a", "copper": "#a65c3a", "wood": "#7a5634"}
STONES = {"ruby": "#8c2232", "sapphire": "#2d5d8a", "emerald": "#2d7350", "amethyst": "#6d4a8c", "garnet": "#6d2030", "amber": "#c07a1e",
          "turquoise": "#3f9a94", "agate": "#8a5a44", "moonstone": "#b9c6d2"}
BEADS = {"glass": ("#3d6f8c", "#b5533a"), "wooden": ("#7a5634", "#4f3722"), "bone": ("#ded3b8", "#b7a884"), "coral": ("#b5493b", "#d98a6c"),
         "amber": ("#c07a1e", "#8f5312"), "jet": ("#26242a", "#48454f")}
PENDANTS = ("gem", "drop", "medallion", "crescent", "star", "locket", "key", "leaf")


# --- What someone wears -----------------------------------------------------------------------

def choose(rng, male, wealth, person, style, elven):
    """The pieces of a person. style: the garment. elven: 1 for elves, about a
    half for half-elves, 0 for others."""
    pieces = []
    holy = {"holy-symbol-silver", "holy-symbol-wooden"} & person["items"]
    if holy:  # its own chain, below any other necklace
        deity = person.get("deity") or {}
        pieces.append({"slot": "necklace", "kind": "holy", "metal": "silver" if "holy-symbol-silver" in holy else "wood",
                       "deity": deity.get("slug"), "god": deity.get("name")})
    necklace = _necklace(rng, male, wealth, person, style, elven)
    if necklace:
        pieces.append(necklace)
    metal = _metal(rng, wealth)
    if rng.random() < ((0.06 + 0.06 * elven if male else 0.15 + 0.2 * wealth) + 0.12 * elven):
        kinds = {"ring": 3, "stud": 2, "drop": 2 if wealth >= 2 else 0, "pearl": 2 if wealth == 3 else 0, "hoop": 1, "cuff": 4 * elven}
        if male:
            kinds.update(drop=0, pearl=0)
        pieces.append({"slot": "earrings", "kind": rng.choices(list(kinds), list(kinds.values()))[0], "metal": metal, "stone": _stone(rng, wealth)})
    if style in ("gown", "robe", "doublet", "tunic", "wrap", "high_collar") and rng.random() < (0.03, 0.08, 0.2, 0.3)[wealth]:
        kinds = {"disc": 2 if wealth >= 2 else 0, "ring": 3 if wealth < 3 else 1, "leaf": 1 + 4 * elven, "bar": 1}
        pieces.append({"slot": "brooch", "kind": rng.choices(list(kinds), list(kinds.values()))[0], "metal": _metal(rng, wealth), "stone": _stone(rng, wealth)})
    return pieces


def _metal(rng, wealth):
    if wealth == 3:
        return "gold" if rng.random() < 0.65 else "silver"
    if wealth == 2:
        return rng.choices(("gold", "silver", "bronze"), (1, 5, 3))[0]
    return rng.choice(("bronze", "copper"))


def _stone(rng, wealth):
    return rng.choice(("ruby", "sapphire", "emerald", "amethyst", "moonstone") if wealth == 3 else ("garnet", "amber", "turquoise", "agate"))


def _necklace(rng, male, wealth, person, style, elven):
    # Armour too: the chain hangs over the breastplate or the mail.
    fine = style in ("doublet", "gown", "robe", "high_collar")
    if person["office"] and fine:
        return {"slot": "necklace", "kind": "office", "metal": "gold" if wealth >= 2 else "silver", "stone": _stone(rng, 3)}
    if style == "cowl":
        return None
    chance = ((0.10, 0.10, 0.25, 0.5) if male else (0.12, 0.25, 0.5, 0.8))[wealth]
    if rng.random() >= chance:
        return None
    open_neck = style not in ("doublet", "high_collar")
    if wealth >= 2:
        kinds = {"chain": 5, "layers": 1.5 if not male else 0, "torc": (1.5 if male else 0.8) if open_neck else 0, "beads": 1 if wealth == 2 else 0.4,
                 "pearls": 0 if male else (3 if wealth == 3 else 0.5), "choker": 1.5 if style == "gown" else 0}
    else:
        kinds = {"cord": 4, "beads": 1 if male else 4, "chain": 0.8 * wealth}
    kind = rng.choices(list(kinds), list(kinds.values()))[0]
    pendants = {"gem": 3, "drop": 1 if male else 3, "medallion": 3 if male else 1.5, "crescent": 1, "star": 1, "locket": 0.5 if male else 2, "key": 0.6,
                "leaf": 0.5 + 6 * elven}
    if kind == "cord":
        pendants = {"tooth": 3 if male else 1, "shell": 2, "disc": 3, "leaf": 0.5 + 4 * elven, "medallion": 1}
    beads = ("wooden", "bone", "glass") if wealth < 2 else ("glass", "coral", "amber", "jet")
    return {"slot": "necklace", "kind": kind, "metal": _metal(rng, wealth), "stone": _stone(rng, wealth),
            "pendant": rng.choices(list(pendants), list(pendants.values()))[0], "strands": 2 if rng.random() < 0.3 else 1, "colours": rng.choice(beads)}


# --- Drawing ------------------------------------------------------------------------------------

def _hanging(reach, top, low):
    return [(CX + reach * k / 10, low - (low - top) * abs(k / 10) ** 1.6) for k in range(-10, 11)]


def _chain(s, line, metal, width=2.0):
    s.path(smooth(line), stroke=tint(metal, 0.35), width=width + 1.4)
    s.path(smooth(line), stroke=metal, width=width, extra=' stroke-dasharray="3 1.6"')


def _ball(s, x, y, r, colour, shine="#ffffff"):
    s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="{f_(r)}" fill="{colour}" stroke="{tint(colour, 0.45)}" stroke-width="0.7"/>'
          f'<circle cx="{f_(x - r * 0.32)}" cy="{f_(y - r * 0.32)}" r="{f_(r * 0.28)}" fill="{shine}" opacity="0.85"/>')


def leaf(s, x, y, size, colour, turn=0.0):
    """A leaf whose stalk is at x, y; turn 0 hangs down."""
    def at(a, b):
        return x + (a * math.cos(turn) - b * math.sin(turn)) * size, y + (a * math.sin(turn) + b * math.cos(turn)) * size
    right = [at(a, b) for a, b in ((0, 0), (0.42, 0.45), (0.36, 1.05), (0, 1.7))]
    left = [at(-a, b) for a, b in ((0, 0), (0.42, 0.45), (0.36, 1.05), (0, 1.7))]
    s.path(smooth(right) + "L" + smooth(left[::-1])[1:] + "Z", fill=colour, stroke=tint(colour, 0.35), width=0.9)
    s.path(smooth([at(0, 0.1), at(0, 1.45)]), stroke=tint(colour, 0.5), width=0.7)
    s.path(smooth([at(-0.16, 0.4), at(-0.18, 0.95)]), stroke=mix(colour, "#ffffff", 0.5), width=0.8, opacity=0.7)


def _pendant(s, x, y, kind, metal, stone):
    """Hanging from x, y."""
    edge, shine = tint(metal, 0.3), mix(metal, "#ffffff", 0.5)
    if kind == "gem":
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y + 8)}" r="7.5" fill="{metal}" stroke="{edge}" stroke-width="1.3"/>')
        _ball(s, x, y + 8, 4.2, stone)
    elif kind == "drop":
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y + 3)}" r="2.6" fill="{metal}" stroke="{edge}" stroke-width="0.9"/>')
        s.path(f"M{f_(x)} {f_(y + 4)}q-11 15 0 18q11 -3 0 -18Z", fill=stone, stroke=tint(stone, 0.4), width=1)
        s.add(f'<circle cx="{f_(x - 1.8)}" cy="{f_(y + 13)}" r="1.2" fill="#ffffff" opacity="0.8"/>')
    elif kind == "medallion":
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y + 9)}" r="9" fill="{metal}" stroke="{edge}" stroke-width="1.4"/>'
              f'<circle cx="{f_(x)}" cy="{f_(y + 9)}" r="6" fill="none" stroke="{tint(metal, 0.55)}" stroke-width="1"/>'
              f'<circle cx="{f_(x)}" cy="{f_(y + 9)}" r="2" fill="{tint(metal, 0.6)}"/>')
        s.path(f"M{f_(x - 6)} {f_(y + 4)}q3 -4 7 -3", stroke=shine, width=1.2, opacity=0.8)
    elif kind == "crescent":
        s.path(f"M{f_(x - 7)} {f_(y + 3)}q-2 13 7 14q9 -1 7 -14q-1 8 -7 8q-6 0 -7 -8Z", fill=metal, stroke=edge, width=1)
    elif kind == "star":
        points = [(x + math.sin(k * math.pi / 5) * (8.5 if k % 2 == 0 else 3.7), y + 9 - math.cos(k * math.pi / 5) * (8.5 if k % 2 == 0 else 3.7)) for k in range(10)]
        s.path("M" + "L".join(f"{f_(a)} {f_(b)}" for a, b in points) + "Z", fill=metal, stroke=edge, width=1)
    elif kind == "locket":
        s.add(f'<ellipse cx="{f_(x)}" cy="{f_(y + 9)}" rx="6.5" ry="8.5" fill="{metal}" stroke="{edge}" stroke-width="1.3"/>')
        s.path(f"M{f_(x)} {f_(y + 1)}l0 16", stroke=tint(metal, 0.5), width=0.8)
        s.path(f"M{f_(x - 4)} {f_(y + 5)}q1 -3 3 -3", stroke=shine, width=1.1, opacity=0.8)
    elif kind == "key":
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y + 4)}" r="4" fill="none" stroke="{edge}" stroke-width="3.4"/><circle cx="{f_(x)}" cy="{f_(y + 4)}" r="4" fill="none" stroke="{metal}" stroke-width="2"/>')
        for colour, width in ((edge, 3.4), (metal, 2)):
            s.path(f"M{f_(x)} {f_(y + 8)}l0 13M{f_(x)} {f_(y + 16)}l4 0M{f_(x)} {f_(y + 20)}l4 0", stroke=colour, width=width)
    elif kind == "leaf":
        leaf(s, x, y, 12, metal)
    elif kind == "tooth":
        s.path(f"M{f_(x - 3.5)} {f_(y + 2)}q-1 12 4 18q5 -8 3 -18Z", fill="#e6dcc2", stroke="#6f6146", width=1)
        s.path(f"M{f_(x - 4)} {f_(y + 3)}l8 0", stroke="#4f3722", width=2.6)
    elif kind == "shell":
        s.path(f"M{f_(x)} {f_(y + 1)}q-10 5 -8 14q8 6 16 0q2 -9 -8 -14Z", fill="#d9c3a8", stroke="#7d6549", width=1)
        s.path("".join(f"M{f_(x)} {f_(y + 2)}l{f_(k * 2.6)} 13" for k in (-2, -1, 0, 1, 2)), stroke="#a1876a", width=0.8)
    elif kind == "disc":  # carved wood
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y + 8)}" r="7.5" fill="#7a5634" stroke="#35230f" stroke-width="1.2"/><circle cx="{f_(x)}" cy="{f_(y + 8)}" r="3.5" fill="none" stroke="#4a3219" stroke-width="1.1"/>')


def draw_necklaces(s, items, reach, top, lower=0):
    """Hanging from where they pass behind the neck: reach out from the
    middle, at the height top. lower: how much deeper than usual."""
    base, neck, chin = s.face.neck_y, s.face.neck, s.face.chin
    for item in sorted(items, key=lambda item: item["kind"] != "holy"):  # the long chain first
        if item["slot"] != "necklace":
            continue
        kind, metal, stone = item["kind"], METALS[item["metal"]], STONES.get(item.get("stone"), "#8c2232")
        low = base + lower + 40
        if kind == "holy":  # lower than where any other pendant hangs
            low = base + min(lower, 14) + 66
            line = _hanging(reach, top, low)
            if item["metal"] == "wood":  # on a leather thong
                s.path(smooth(line), stroke="#2f2013", width=2.8)
                s.path(smooth(line), stroke="#6b4a2c", width=1.5)
            else:
                _chain(s, line, metal, 1.7)
            s.add(f'<circle cx="{CX}" cy="{f_(low + 1)}" r="2.4" fill="none" stroke="{tint(metal, 0.35)}" stroke-width="1.6"/>')
            holy_symbols.draw(s, item.get("deity"), metal, CX, low + 2, 1.2)
        elif kind == "chain":
            _chain(s, _hanging(reach, top, low), metal)
            _pendant(s, CX, low, item["pendant"], metal, stone)
        elif kind == "layers":
            _chain(s, _hanging(reach, top, low - 17), metal, 1.6)
            _chain(s, _hanging(reach, top, low + 4), metal, 1.6)
            _pendant(s, CX, low + 4, item["pendant"], metal, stone)
        elif kind == "cord":
            line = smooth(_hanging(reach, top, low))
            s.path(line, stroke="#2f2013", width=2.6)
            s.path(line, stroke="#6b4a2c", width=1.4)
            _pendant(s, CX, low, item["pendant"], metal, stone)
        elif kind in ("beads", "pearls"):
            one, other = ("#efe8dc", "#efe8dc") if kind == "pearls" else BEADS[item["colours"]]
            for strand in range(item["strands"]):
                line = _hanging(reach, top, low - 15 * strand)
                size = 3.1 if kind == "pearls" else 3.6
                length = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
                for k, (x, y) in enumerate(evenly(line, round(length / (2 * size)))):
                    _ball(s, x, y, size, other if k % 4 == 2 else one)
        elif kind == "choker":  # a ribbon round the neck itself
            y = chin + 24
            line = [(CX - neck - 1, y - 5), (CX - neck * 0.6, y + 4), (CX, y + 8), (CX + neck * 0.6, y + 4), (CX + neck + 1, y - 5)]
            s.path(smooth(line), stroke="#1c1518", width=9)
            s.path(smooth(line), stroke=tint(stone, 0.55), width=7)
            _pendant(s, CX, y + 3, "gem", metal, stone)
        elif kind == "torc":  # a stiff open ring of twisted metal
            half = [(CX + reach * a, top + (base + 20 - top) * b) for a, b in ((1.0, 0.0), (0.86, 0.42), (0.56, 0.8), (0.16, 0.99))]
            for side in (half, mirror(half)):
                s.path(smooth(side), stroke=tint(metal, 0.3), width=9)
                s.path(smooth(side), stroke=metal, width=6.6)
                s.path(smooth([(x, y - 1.2) for x, y in side]), stroke=mix(metal, "#ffffff", 0.45), width=1.8, opacity=0.8)
                s.path(smooth(side), stroke=tint(metal, 0.5), width=6.6, opacity=0.45, extra=' stroke-dasharray="1.2 3.6"')
                _ball(s, *side[-1], 5.6, metal)
        elif kind == "office":  # broad links over the shoulders and a badge
            line = _hanging(reach, top, low + 6)
            s.path(smooth(line), stroke=tint(metal, 0.35), width=4)
            length = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
            count = max(8, round(length / 17) // 2 * 2)
            for k, (x, y) in enumerate(evenly(line, count)):
                if k == count // 2:
                    continue
                if k % 2:
                    _ball(s, x, y, 3.4, stone)
                else:
                    s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="6" fill="{metal}" stroke="{tint(metal, 0.3)}" stroke-width="1.3"/>'
                          f'<circle cx="{f_(x)}" cy="{f_(y)}" r="2.4" fill="{tint(metal, 0.55)}"/>')
            y = low + 14
            s.add(f'<circle cx="{CX}" cy="{f_(y)}" r="13" fill="{metal}" stroke="{tint(metal, 0.3)}" stroke-width="1.6"/>'
                  f'<circle cx="{CX}" cy="{f_(y)}" r="9.5" fill="none" stroke="{tint(metal, 0.5)}" stroke-width="1.1"/>')
            _ball(s, CX, y, 5, stone)


def draw_brooches(s, items):
    """On the chest, to the right of the picture."""
    f = s.face
    for item in items:
        if item["slot"] != "brooch":
            continue
        metal, stone = METALS[item["metal"]], STONES[item["stone"]]
        x, y = CX + f.shoulder * 0.46, f.neck_y + 62
        s.spot(x + 2, y + 4, 11, 8, "#120c08", 0.4, 3)
        if item["kind"] == "disc":
            s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="10.5" fill="{metal}" stroke="{tint(metal, 0.3)}" stroke-width="1.4"/>')
            for k in range(8):
                a = k * math.tau / 8
                _ball(s, x + math.cos(a) * 7.6, y + math.sin(a) * 7.6, 1.5, mix(metal, "#ffffff", 0.35))
            _ball(s, x, y, 4.6, stone)
        elif item["kind"] == "ring":  # an open ring with its pin
            for colour, width in ((tint(metal, 0.3), 5), (metal, 3.2)):
                s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="9" fill="none" stroke="{colour}" stroke-width="{width}"/>')
            for colour, width in ((tint(metal, 0.3), 3.2), (metal, 1.8)):
                s.path(f"M{f_(x - 4)} {f_(y - 13)}l9 28", stroke=colour, width=width)
        elif item["kind"] == "leaf":
            leaf(s, x - 5, y + 9, 13, metal, math.radians(215))
            leaf(s, x - 5, y + 9, 10, metal, math.radians(165))
        else:
            s.path(f"M{f_(x - 13)} {f_(y + 3)}l26 -6", stroke=tint(metal, 0.3), width=7)
            s.path(f"M{f_(x - 13)} {f_(y + 3)}l26 -6", stroke=metal, width=4.8)
            _ball(s, x, y, 3.4, stone)


def draw_earrings(s, items):
    """At the lobes; drawn after the ears."""
    f = s.face
    for item in items:
        if item["slot"] != "earrings":
            continue
        kind, metal, stone = item["kind"], METALS[item["metal"]], STONES[item["stone"]]
        size = f.ear_size
        for side in (-1, 1):
            root, (a, b) = CX + side * (f.edge(f.eye_y + 8) - 3), f.ears[6]
            x, y = root + side * (a + 1) * size, f.eye_y + 8 + (b - 2) * size
            if kind == "cuff":  # a band round the upper edge of the ear
                (a, b), (c, d) = f.ears[3], f.ears[2]
                for share in (0.1, 0.34):
                    x, y = root + side * (a + (c - a) * share) * size, f.eye_y + 8 + (b + (d - b) * share) * size
                    for colour, width in ((tint(metal, 0.3), 4), (metal, 2.6)):
                        s.path(f"M{f_(x + side * 1.5)} {f_(y + 1)}l{f_(-side * 8)} -3", stroke=colour, width=width)
            elif kind == "stud":
                _ball(s, x, y, 2.6, stone if item["metal"] != "copper" else metal)
            elif kind == "pearl":
                s.path(f"M{f_(x)} {f_(y)}l0 6", stroke=tint(metal, 0.6), width=1.4)
                _ball(s, x, y + 9, 3.6, "#efe8dc")
            elif kind == "drop":
                s.path(f"M{f_(x)} {f_(y)}l0 7", stroke=tint(metal, 0.6), width=1.6)
                s.path(f"M{f_(x)} {f_(y + 6)}q-6 9 0 12q6 -3 0 -12Z", fill=stone, stroke=tint(metal, 0.5), width=1)
            else:
                r = 8 if kind == "hoop" else 4
                for colour, width in ((tint(metal, 0.4), 2.6), (metal, 1.6)):
                    s.add(f'<circle cx="{f_(x)}" cy="{f_(y + r - 1)}" r="{r}" fill="none" stroke="{colour}" stroke-width="{width}"/>')


def draw_circlet(s, kind, metal, stone, line):
    """kind: circlet (plain, with a stone), twisted, diadem or leaves; line:
    from one edge of the hair to the other."""
    metal, stone = METALS[metal], STONES[stone]
    x, y = line[len(line) // 2]
    if kind == "diadem":
        peak = [along(line, t) for t in (0.18, 0.34, 0.5, 0.66, 0.82)]
        over = [(a, b - h) for (a, b), h in zip(peak, (1, 7, 20, 7, 1))]
        s.path("M" + "L".join(f"{f_(a)} {f_(b)}" for a, b in over) + "L" + smooth(peak[::-1])[1:] + "Z", fill=metal, stroke=tint(metal, 0.3), width=1.2)
        for a, b in (over[1], over[3]):
            _ball(s, a, b + 3, 2, stone)
    s.path(smooth(line), stroke=tint(metal, 0.3), width=6)
    s.path(smooth(line), stroke=metal, width=4)
    if kind == "twisted":
        s.path(smooth(line), stroke=tint(metal, 0.45), width=4, opacity=0.8, extra=' stroke-dasharray="1.4 3.2"')
    s.path(smooth([(a, b - 1) for a, b in line]), stroke=mix(metal, "#ffffff", 0.6), width=1, opacity=0.8)
    if kind == "leaves":
        for k in range(1, 6):
            for side in (-1, 1):
                a, b = along(line, 0.5 + side * 0.07 * k)
                leaf(s, a, b, 8.5 - 0.6 * k, metal, math.radians(side * -(118 + 4 * k)))
        leaf(s, x, y + 2, 9, metal, math.pi)
    if kind in ("circlet", "diadem", "leaves"):
        _ball(s, x, y if kind != "diadem" else y - 8, 4.6, stone)


# --- In words --------------------------------------------------------------------------------------

def _a(words):
    return ("an " if words[0] in "aeiou" else "a ") + words


def words(item):
    """"a silver chain with an amber pendant", "gold earrings"."""
    kind, metal, stone = item["kind"], item["metal"], item.get("stone")
    if item["slot"] == "earrings":
        return {"drop": f"{stone} earrings", "pearl": "pearl earrings", "stud": "ear studs", "hoop": f"{metal} hoop earrings", "cuff": f"{metal} ear cuffs"}.get(
            kind, f"{metal} earrings")
    if item["slot"] == "brooch":
        return {"leaf": _a(f"{metal} leaf brooch"), "disc": _a(f"{metal} brooch set with {stone}")}.get(kind, _a(f"{metal} brooch"))
    if kind == "holy":
        god = item.get("god")
        return f"a {'wooden' if metal == 'wood' else metal} holy symbol" + (f" of {god}" if god else "")
    if kind == "office":
        return _a(f"{metal} chain of office")
    if kind == "torc":
        return _a(f"{metal} torc")
    if kind == "choker":
        return f"a ribbon round the neck with {_a(stone)}"
    if kind == "pearls":
        return "two strings of pearls" if item["strands"] > 1 else "a string of pearls"
    if kind == "beads":
        return ("two strings" if item["strands"] > 1 else "a string") + f" of {item['colours']} beads"
    hung = {"gem": _a(f"{stone} pendant"), "drop": _a(f"{stone} drop"), "tooth": "an animal's tooth", "shell": "a shell", "disc": "a carved wooden disc",
            "star": "a star pendant", "crescent": "a crescent pendant", "leaf": "a leaf pendant"}.get(item["pendant"], _a(item["pendant"]))
    if kind == "cord":
        return f"{hung} on a cord"
    return f"{'two ' + metal + ' chains' if kind == 'layers' else _a(metal + ' chain')} with {hung}"

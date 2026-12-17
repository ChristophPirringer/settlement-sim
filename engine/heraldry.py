"""A settlement's coat of arms: designed from its seed and its facts by the
rules of heraldry, and drawn as a shield (with its outer ornaments) or as a
banner. No words, no blazon. Pure Python.

design() makes the arms; clean() checks arms that were stored or edited by
hand; svg() draws them. A design is a flat dict (DEFAULTS has every key):

  shape                the shield's outline (SHAPES)
  division, line       how the field is divided (DIVISIONS) and the line of
                       the partition (LINES); field and field2 its tinctures
  ordinary, ordinary_tincture   a band over a plain field (ORDINARIES)
  charge, variant, tincture, count   the main charge, its drawing, the
                       tincture it wants and how many (on a plain field)
  second, second_variant  another charge: in the chief, the 2nd and 3rd
                       quarters, or on an inescutcheon
  chief, chief_count   a band across the top (its tincture) and how many
                       charges on it
  bordure, roundels    a border (its tincture), with coins on it
  canton               a square in the top corner (its tincture)
  escutcheon           a small shield in the middle (its tincture)
  holy, deity          where the god's emblem goes (HOLY_PLACES) and whose
  diaper               a faint pattern over the field
  crown, crown_gold    a mural crown of 3 to 5 towers above the shield
  branches, behind     branches round the shield, things crossed behind it
  helmet, mantling, crest, supporters   a helmet over the shield with its
                       mantling and crest, beasts holding the shield
                       (engine/heraldry_ornaments.py); a helmet takes the
                       crown's place, supporters the branches'

A charge sits on what is under it: when its tincture would break the rule
of tincture (metal on metal, colour on colour) it takes another one.
"""
import math
from functools import lru_cache

from . import heraldry_ornaments as ornaments
from . import holy_symbols
from .drawing import compact, f_, mix, smooth, tint
from .heraldry_charges import DRAWINGS, VARIANTS, moved, transform
from .rng import make_rng, weighted_choice

TINCTURES = {
    "or": "#e8b730", "argent": "#f2f0ea",
    "gules": "#bf2b2b", "azure": "#2a5aa6", "vert": "#2d7c3b", "sable": "#2a2622", "purpure": "#763d82",
    "ermine": "#f2f0ea",
}
METALS = ("or", "argent", "ermine")  # ermine counts as a metal
COLOURS = ("gules", "azure", "vert", "sable", "purpure")
INK = "#1f1b17"

SHAPES = ("heater", "french", "round")
DIVISIONS = ("plain", "per_pale", "per_fess", "per_bend", "per_bend_sinister", "per_chevron", "quarterly", "per_saltire",
             "tierced", "gyronny", "paly", "barry", "bendy", "chequy")
PATTERNED = ("gyronny", "paly", "barry", "bendy", "chequy")  # no room for charges on the field
LINES = ("straight", "wavy", "indented", "dancetty", "embattled", "engrailed")
LINED = ("per_pale", "per_fess", "per_bend", "per_bend_sinister", "per_chevron", "paly", "barry")
ORDINARIES = ("", "fess", "pale", "bend", "chevron", "cross", "saltire")
HOLY_PLACES = ("", "chief", "centre", "canton", "inescutcheon")
BRANCHES = ("", "laurel", "oak", "palm")
BEHIND = ("", "swords", "keys", "anchors", "croziers")
CROWNS = (0, 3, 4, 5)
CHARGES = tuple(DRAWINGS)

DEFAULTS = {
    "shape": "heater", "division": "plain", "line": "straight", "field": "azure", "field2": "or",
    "ordinary": "", "ordinary_tincture": "or",
    "charge": "star", "variant": 0, "tincture": "or", "count": 1, "second": "star", "second_variant": 0,
    "chief": "", "chief_count": 0, "bordure": "", "roundels": False, "canton": "", "escutcheon": "",
    "holy": "", "deity": "", "diaper": False, "crown": 0, "crown_gold": False, "branches": "", "behind": "",
    "helmet": "", "mantling": False, "crest": "", "supporters": "",
}
_CHOICES = {
    "shape": SHAPES, "division": DIVISIONS, "line": LINES, "field": tuple(TINCTURES), "field2": tuple(TINCTURES),
    "ordinary": ORDINARIES, "ordinary_tincture": tuple(TINCTURES), "charge": CHARGES, "variant": tuple(range(VARIANTS)),
    "tincture": tuple(t for t in TINCTURES if t != "ermine"), "count": (1, 2, 3), "second": CHARGES,
    "second_variant": tuple(range(VARIANTS)), "chief": ("",) + tuple(TINCTURES), "chief_count": (0, 1, 2, 3),
    "bordure": ("",) + tuple(TINCTURES), "canton": ("",) + tuple(TINCTURES), "escutcheon": ("",) + tuple(TINCTURES),
    "holy": HOLY_PLACES, "crown": CROWNS, "branches": BRANCHES, "behind": BEHIND,
    "helmet": ornaments.HELMETS, "crest": ornaments.CRESTS, "supporters": ornaments.SUPPORTERS,
}


def metal(tincture):
    return tincture in METALS


def clean(arms):
    """The arms with every key, each value allowed; anything unknown takes
    its default (stored or edited arms never break the drawing)."""
    arms = arms if isinstance(arms, dict) else {}
    out = {}
    for key, default in DEFAULTS.items():
        value = arms.get(key, default)
        if isinstance(default, bool):
            value = value is True
        elif key == "deity":
            value = value if isinstance(value, str) and len(value) <= 60 else ""
        elif value not in _CHOICES[key] or isinstance(value, bool):
            value = default
        out[key] = value
    # What cannot go together: a crest and mantling need a helmet, which
    # stands where a crown would; supporters stand where branches would.
    if not out["helmet"]:
        out["mantling"], out["crest"] = False, ""
    else:
        out["crown"], out["crown_gold"] = 0, False
    if out["supporters"]:
        out["branches"] = ""
    return out


# --- Where the arms come from -----------------------------------------------------------------

# The charges a resource suggests: by name first, then by its category.
RESOURCE_CHARGES = {
    "vineyards": ("grapes",), "orchards": ("fruit",), "citrus": ("fruit",), "dates": ("fruit", "tree"), "tropical-fruit": ("fruit",),
    "olives": ("tree", "fruit"), "cattle": ("bull",), "sheep": ("ram",), "goats": ("ram",), "pigs": ("boar",), "poultry": ("martlet",),
    "horses": ("horse",), "camels": ("horse",), "mules-and-donkeys": ("horse",), "reindeer": ("stag",), "bees": ("bee",),
    "silkworms": ("flower",), "war-dogs": ("sword",), "shellfish": ("escallop",), "pearls": ("escallop",), "coral": ("escallop",),
    "whales": ("fish", "ship"), "hides-and-leather": ("bull",), "exotic-feathers": ("martlet",), "bears": ("stag",),
    "reeds-and-willow": ("leaf",), "bamboo": ("leaf",), "firewood": ("tree",), "peat": ("flame",), "coal": ("flame",),
    "building-stone": ("tower",), "glass-sand": ("cup",), "pumice-and-obsidian": ("mount", "flame"), "hot-springs": ("fountain",),
    "salt": ("cup",), "sulphur": ("flame",), "saltpetre": ("flame",), "adamantine": ("tools", "star"), "mithral": ("tools", "star"),
    "star-metal": ("star",), "dragon-hoard": ("crown", "roundel"), "hops": ("leaf",), "tea": ("leaf",), "incense-resins": ("flame",),
    "spring-water": ("fountain",), "living-spring": ("fountain",), "ancient-ruins": ("tower",), "planar-rift": ("star", "crescent"),
    "phoenix-feathers": ("flame", "martlet"), "cold-iron": ("tools",), "giant-insects": ("bee",), "giant-mounts": ("horse",),
    "exotic-beasts": ("eagle",), "glowing-fungus": ("crescent",),
}
CATEGORY_CHARGES = {
    "grain": ("garb",), "produce": ("fruit", "garb"), "livestock": ("bull", "ram"), "fish": ("fish",), "game": ("stag",),
    "timber": ("tree",), "fuel": ("flame",), "stone": ("mount", "tower"), "clay": ("cup",), "minerals": ("tools",),
    "dye": ("flower",), "metal": ("tools",), "precious": ("roundel", "crown"), "gems": ("gem",), "fibre": ("flower",),
    "spice": ("flower",), "herbs": ("leaf", "flower"), "drink": ("cup",), "magical": ("star", "crescent"), "creature": ("eagle",),
}
TAG_CHARGES = {
    "forest": ("tree",), "jungle": ("leaf",), "mountain": ("mount",), "hills": ("mount",), "marsh": ("leaf",), "desert": ("sun",),
    "arid": ("sun",), "tundra": ("star",), "arctic": ("star",), "volcanic": ("flame",), "island": ("ship",), "underground": ("gem", "tools"),
    "planar": ("star",), "plains": ("garb",), "river": ("fish",), "lake": ("fish",), "coastal": ("ship", "escallop"), "delta": ("fish",),
    "oasis": ("fountain",), "capital": ("crown", "eagle"), "trade-route": ("key", "wheel"), "port": ("ship",), "frontier": ("sword", "tower"),
    "fortress": ("tower",), "mining-town": ("tools",), "university-town": ("book",), "pilgrimage-site": ("escallop",),
    "magical-nexus": ("star", "crescent"), "boomtown": ("roundel",), "war-torn": ("sword",), "warm": ("sun",),
}
RACE_CHARGES = {
    "dwarf": ("tools", "mount", "tower"), "elf": ("tree", "leaf", "star", "crescent"), "gnome": ("gem", "key", "wheel"),
    "halfling": ("garb", "fruit", "flower"), "half-orc": ("boar", "sword", "flame"), "orc": ("boar", "sword", "flame"),
    "human": ("eagle", "tower", "key"), "half-elf": ("flower", "star"),
}


def charge_weights(facts):
    """How likely each charge is: the resources the settlement is known for
    weigh most, then its conditions, terrain and water, then its races."""
    weights = {}

    def add(kinds, weight):
        for kind in kinds:
            weights[kind] = weights.get(kind, 0) + weight / len(kinds)

    for rank, (slug, category) in enumerate(facts.get("resources", ())[:3]):
        add(RESOURCE_CHARGES.get(slug) or CATEGORY_CHARGES.get(category, ("star",)), (8, 5, 3)[rank])
    for tag in facts.get("tags", ()):
        if tag in TAG_CHARGES:
            add(TAG_CHARGES[tag], 3)
    for race in facts.get("races", ()):
        add(RACE_CHARGES.get(race, ()) or ("star",), 2)
    return weights or {"star": 1, "tower": 1, "key": 1}


def _colours(facts):
    tags, races = set(facts.get("tags", ())), set(facts.get("races", ()))
    weights = {"gules": 4, "azure": 4, "vert": 2, "sable": 1.5, "purpure": 0.8}
    if tags & {"river", "lake", "coastal", "delta", "oasis", "port", "island"}:
        weights["azure"] += 3
    if tags & {"forest", "jungle", "marsh"} or races & {"elf", "half-elf", "halfling"}:
        weights["vert"] += 3
    if tags & {"mining-town", "underground", "volcanic"} or races & {"dwarf", "half-orc", "orc"}:
        weights["sable"] += 2
        weights["gules"] += 1
    if tags & {"magical-nexus", "capital", "university-town"}:
        weights["purpure"] += 2
    if tags & {"fortress", "frontier", "war-torn"}:
        weights["gules"] += 2
    return weights


def size_level(facts):
    """How elaborate the arms are, 0 to 3: by size, wealth and rank."""
    score = facts.get("size", 0) + (facts.get("wealth", 50) - 50) / 25 + (1 if "capital" in facts.get("tags", ()) else 0)
    return 0 if score < 2.5 else 1 if score < 4 else 2 if score < 5.5 else 3


def design(seed, facts, draw=0):
    """The arms for a settlement: seed, facts (size 0 for a thorp to 7 for a
    metropolis, wealth 0-100, tags, resources [(slug, category)] best first,
    races (dominant first), deity: the slug of the main faith or "") and the
    number of the drawing (each "draw another" adds one)."""
    rng = make_rng(seed, "arms", draw)
    tags = set(facts.get("tags", ()))
    size = facts.get("size", 0)
    level = size_level(facts)
    weights = charge_weights(facts)
    main = weighted_choice(rng, weights)
    rest = {kind: weight for kind, weight in weights.items() if kind != main} or {"star": 1, "crescent": 1}
    second = weighted_choice(rng, rest)

    colours = _colours(facts)
    colour = weighted_choice(rng, colours)
    other = weighted_choice(rng, {c: w for c, w in colours.items() if c != colour})
    gold = 1.0 + facts.get("wealth", 50) / 50 + (1 if "capital" in tags else 0)
    shiny = weighted_choice(rng, {"or": gold, "argent": 1.6})
    field, field2 = (colour, shiny) if rng.random() < 0.55 else (shiny, colour)
    arms = dict(DEFAULTS, shape=_shape(rng, facts), field=field, field2=field2, charge=main, variant=rng.randrange(VARIANTS),
                tincture=field2, second=second, second_variant=rng.randrange(VARIANTS))

    layout = weighted_choice(rng, [
        {"plain1": 5, "plain3": 2, "ordinary": 2, "divided": 1},
        {"plain1": 2, "plain2": 1, "plain3": 2, "ordinary": 3, "divided": 3, "tierced": 1},
        {"plain3": 1, "ordinary": 3, "divided": 3, "tierced": 1, "per_saltire": 1, "quarterly": 2, "patterned": 1.5},
        {"ordinary": 2, "divided": 2, "quarterly": 3, "patterned": 2, "per_saltire": 1, "tierced": 1},
    ][level])
    if layout.startswith("plain"):
        arms["count"] = int(layout[-1])
    elif layout == "ordinary":
        choices = ("fess", "pale", "bend", "chevron") + (("cross", "saltire") if level >= 2 else ())
        arms["ordinary"] = choices[rng.randrange(len(choices))]
        arms["ordinary_tincture"], arms["tincture"] = field2, field2
    elif layout == "divided":
        choices = ("per_pale", "per_fess") if level == 0 else ("per_pale", "per_fess", "per_bend", "per_bend_sinister", "per_chevron")
        arms["division"] = choices[rng.randrange(len(choices))]
    elif layout == "patterned":
        choices = ("paly", "barry", "bendy") + (("gyronny", "chequy") if level >= 3 else ())
        arms["division"] = choices[rng.randrange(len(choices))]
        arms["escutcheon"] = shiny if field == colour else colour
        arms["tincture"] = colour if metal(arms["escutcheon"]) else shiny
    else:
        arms["division"] = layout
    if arms["division"] in LINED or arms["ordinary"] in ("fess", "pale", "bend", "chevron"):
        if rng.random() < (0, 0.35, 0.6, 0.6)[level]:
            arms["line"] = _line(rng, tags)

    if level >= 1 and rng.random() < (0, 0.2, 0.4, 0.5)[level]:
        arms["chief"], arms["chief_count"] = _chief(rng, arms, other, level)
    if level >= 2 and rng.random() < (0, 0, 0.3, 0.55)[level]:
        # Of the other class than the field's first tincture, and neither of the field's.
        wanted = [t for t in ((other,) if metal(field) else ("argent", "or")) if t not in (field, field2)]
        arms["bordure"] = wanted[0] if wanted else ("gules" if "gules" not in (field, field2) else "azure")
        arms["roundels"] = level == 3 and rng.random() < 0.5
    if level == 3 and not arms["escutcheon"] and arms["division"] not in ("plain",) and rng.random() < 0.25:
        arms["escutcheon"] = shiny if not metal(arms["field"]) else other
    arms["diaper"] = rng.random() < (0, 0.1, 0.3, 0.7)[level]

    deity = facts.get("deity") or ""
    if deity and tags & {"holy-city", "pilgrimage-site"}:
        _holy(rng, arms, deity, other, shiny, level)
    if arms["escutcheon"] and arms["division"] not in PATTERNED:
        arms["bordure"], arms["roundels"] = "", False  # too crowded with both: the charges would have no room

    # Outer ornaments: by size and wealth.
    arms["crown"] = {4: 3, 5: 4, 6: 5, 7: 5}.get(size, 3 if size == 3 and level >= 2 else 0)
    arms["crown_gold"] = bool(arms["crown"]) and ("capital" in tags or facts.get("wealth", 50) >= 70)
    if rng.random() < (0, 0, 0.5 if facts.get("wealth", 50) >= 60 else 0.15, 0.8)[level]:
        if tags & {"desert", "arid", "oasis", "holy-city", "pilgrimage-site"}:
            arms["branches"] = "palm"
        else:
            arms["branches"] = "oak" if tags & {"forest"} or main == "tree" else "laurel"
    behind = [kind for kind, wanted in (("swords", {"fortress", "frontier", "war-torn"}), ("anchors", {"port"}),
                                        ("keys", {"trade-route", "capital"}), ("croziers", {"holy-city"})) if tags & wanted]
    if behind and level >= 2 and rng.random() < (0, 0, 0.3, 0.6)[level]:
        arms["behind"] = behind[rng.randrange(len(behind))]
    _ornaments(make_rng(seed, "arms ornaments", draw), arms, facts, level, main)
    return clean(arms)


def _ornaments(rng, arms, facts, level, main):
    """Supporters for great towns, now and then a helmet with its mantling
    and crest (rarer: they belong to families). Their own random numbers,
    so the rest of the arms stay as they were."""
    tags, races = set(facts.get("tags", ())), set(facts.get("races", ()))
    if rng.random() < (0, 0, 0.15, 0.45)[level]:
        kinds = {"lions": 4, "bears": 2 * bool(tags & {"forest", "mountain", "hills"} or "dwarf" in races),
                 "wolves": 2 * bool(tags & {"frontier", "tundra", "arctic", "hills"}), "stags": 2 * bool(tags & {"forest"} or "elf" in races)}
        arms["supporters"] = weighted_choice(rng, {k: w for k, w in kinds.items() if w})
        arms["branches"] = ""
    if level >= 2 and rng.random() < (0, 0, 0.08, 0.2)[level]:
        arms["helmet"] = "royal" if "capital" in tags else weighted_choice(rng, {"tilting": 2, "barred": 1})
        arms["mantling"] = True
        arms["crest"] = weighted_choice(rng, {"plumes": 2, "wings": 2, "horns": 1, "charge": 2 if main in CREST_CHARGES else 0})


# Charges that stand well on a helmet as a crest.
CREST_CHARGES = ("eagle", "martlet", "lion", "wolf", "bear", "boar", "stag", "bull", "ram", "horse", "tower", "star", "crown", "flame",
                 "flower", "tree", "sun", "garb")


def _shape(rng, facts):
    races = facts.get("races", ())
    weights = {"heater": 6, "french": 2, "round": 2}
    if races and races[0] in ("dwarf", "gnome"):
        weights["french"] += 6
    if races and races[0] == "halfling":
        weights["round"] += 6
    return weighted_choice(rng, weights)


def _line(rng, tags):
    weights = {"wavy": 1, "indented": 2, "dancetty": 1, "embattled": 1, "engrailed": 2}
    if tags & {"river", "lake", "coastal", "delta", "port", "island"}:
        weights["wavy"] += 6
    if tags & {"fortress", "frontier", "capital"}:
        weights["embattled"] += 4
    if tags & {"mountain", "hills"}:
        weights["dancetty"] += 3
    return weighted_choice(rng, weights)


def _chief(rng, arms, other, level):
    """A chief's tincture: of the other class than the field it sits on."""
    if metal(arms["field"]):
        tincture = other if other != arms["field2"] else "azure" if arms["field2"] != "azure" else "gules"
    else:
        tincture = "argent" if arms["field2"] == "or" else "or"
    return tincture, (1 if level == 1 else rng.choice((1, 3)) if level == 2 else 3)


def _holy(rng, arms, deity, other, shiny, level):
    """The god's emblem, always on a colour, somewhere on the arms."""
    places = {"chief": 3, "centre": 2, "inescutcheon": 2}
    if not arms["chief"]:
        places["canton"] = 1
    place = weighted_choice(rng, places)
    arms["holy"], arms["deity"] = place, deity
    colour = other if not metal(other) else "azure"
    if place == "chief":
        if metal(arms["field"]):
            arms["chief"] = colour if colour != arms["field2"] else ("gules" if colour != "gules" else "azure")
        else:
            arms["chief"] = colour if colour != arms["field"] else ("azure" if colour != "azure" else "gules")
        arms["chief_count"] = 3 if level >= 2 else 1
    elif place == "centre":
        arms.update(division="plain", ordinary="", escutcheon="", count=1, line="straight",
                    second=arms["charge"], second_variant=arms["variant"])
        if metal(arms["field"]):
            arms["field"], arms["field2"] = arms["field2"] if not metal(arms["field2"]) else colour, arms["field"]
        arms["chief"], arms["chief_count"] = shiny, (3 if level >= 1 else 2)
        arms["tincture"] = arms["field"] if not metal(arms["field"]) else colour
    elif place == "canton":
        arms["canton"] = colour if colour != arms["field"] else ("gules" if colour != "gules" else "azure")
    else:
        arms["escutcheon"] = colour if colour != arms["field"] else ("gules" if colour != "gules" else "azure")
        if arms["division"] in PATTERNED:  # the main charge goes up into a chief
            arms["second"], arms["second_variant"] = arms["charge"], arms["variant"]
            arms["chief"] = shiny if arms["escutcheon"] != shiny else "argent"
            arms["chief_count"] = 3


# --- Geometry ---------------------------------------------------------------------------------

W, H, BOTTOM = 200.0, 240.0, 232.0  # the shield's frame; BOTTOM: where its field ends
CHIEF = 64.0  # the chief's depth


def _cubic(a, b, c, d, steps=16):
    return [((1 - t) ** 3 * a[0] + 3 * (1 - t) ** 2 * t * b[0] + 3 * (1 - t) * t * t * c[0] + t ** 3 * d[0],
             (1 - t) ** 3 * a[1] + 3 * (1 - t) ** 2 * t * b[1] + 3 * (1 - t) * t * t * c[1] + t ** 3 * d[1])
            for t in (i / steps for i in range(1, steps + 1))]


def outline(shape, banner=False):
    """The shield's (or the banner's) outline, as points clockwise from the
    top left corner."""
    if banner:
        if shape == "french":  # swallow-tailed
            return [(0, 0), (W, 0), (W, 258), (W / 2, 222), (0, 258)]
        if shape == "round":
            return [(0, 0), (W, 0), (W, 236), (0, 236)]
        return [(0, 0), (W, 0), (W, 214), (W / 2, 252), (0, 214)]
    if shape == "french":
        right = [(W, 0), (W, 190)] + _cubic((W, 190), (W, 214), (184, 222), (150, 222)) + [(126, 222)] + \
            _cubic((126, 222), (112, 222), (102, 230), (100, H))
    elif shape == "round":
        right = [(W, 0), (W, 132)] + _cubic((W, 132), (W, 192), (156, H), (100, H))
    else:
        right = [(W, 0), (W, 100)] + _cubic((W, 100), (W, 170), (150, 215), (100, H))
    left = [(W - x, y) for x, y in right[::-1][1:-1]]
    return [(0, 0)] + right + left


def _path(points, closed=True):
    return "M" + "L".join(f"{f_(x)} {f_(y)}" for x, y in points) + ("Z" if closed else "")


# The partition lines: (period, depth) in the shield's units.
_PATTERNS = {"wavy": (44, 6), "indented": (18, 5), "dancetty": (56, 11), "embattled": (28, 7), "engrailed": (26, 6)}


def edge(p, q, line):
    """Points from p to q along a partition line; the pattern is centred
    on the middle of the line."""
    if line not in _PATTERNS:
        return [p, q]
    length = math.dist(p, q)
    ux, uy = (q[0] - p[0]) / length, (q[1] - p[1]) / length
    nx, ny = -uy, ux
    period, depth = _PATTERNS[line]
    if line == "embattled" and abs(ux) > 0.05 and abs(uy) > 0.05:  # smaller battlements on a slant
        period, depth = 20, 5
    count = max(2, round(length / period / 2) * 2)  # an even number, so the middle is a node
    period = length / count
    offsets = []
    if line == "wavy":
        offsets = [(t, depth * math.sin(math.tau * t / period)) for t in (length * i / (count * 12) for i in range(count * 12 + 1))]
    elif line in ("indented", "dancetty"):
        offsets = [(i * period / 2, 0 if i % 2 == 0 else depth * (1 if i % 4 == 1 else -1)) for i in range(count * 2 + 1)]
    elif line == "embattled":
        for i in range(count):
            off = depth if i % 2 else -depth
            offsets += [(i * period, off), ((i + 1) * period, off)]
    else:  # engrailed: arcs biting into one side
        offsets = [(t, depth * (1 - abs(math.sin(math.pi * t / period)))) for t in (length * i / (count * 8) for i in range(count * 8 + 1))]
    return [(p[0] + ux * t + nx * off, p[1] + uy * t + ny * off) for t, off in offsets]


def _band(a0, a1, b0, b1, line):
    """A band between two parallel lines a and b."""
    return edge(a0, a1, line) + edge(b0, b1, line)[::-1]


def field_parts(division, line, top=0.0):
    """The field's parts: (points, 0 or 1 for field or field2)."""
    lo, hi = -20.0, 260.0
    left, right = -20.0, 220.0
    mid_y = top + (BOTTOM - top) * 0.45
    if division == "per_pale":
        cut = edge((100, lo), (100, hi), line)
        return [(cut + [(left, hi), (left, lo)], 0), (cut + [(right, hi), (right, lo)], 1)]
    if division == "per_fess":
        cut = edge((left, mid_y), (right, mid_y), line)
        return [(cut + [(right, lo), (left, lo)], 0), (cut + [(right, hi), (left, hi)], 1)]
    if division in ("per_bend", "per_bend_sinister"):
        cut = edge((left, top + left), (240, top + 240), line)
        parts = [(cut + [(240, lo), (left, lo)], 0), (cut + [(240, hi), (left, hi)], 1)]
        if division == "per_bend_sinister":
            parts = [([(W - x, y) for x, y in points], i) for points, i in parts]
        return parts
    if division == "per_chevron":
        apex = (100, top + (BOTTOM - top) * 0.3)
        cut = edge((left, apex[1] + 90), apex, line) + edge(apex, (right, apex[1] + 90), line)[1:]
        return [(cut + [(right, lo), (left, lo)], 0), (cut + [(right, hi), (left, hi)], 1)]
    if division == "quarterly":
        return [([(left, lo), (100, lo), (100, mid_y), (left, mid_y)], 0), ([(100, lo), (right, lo), (right, mid_y), (100, mid_y)], 1),
                ([(left, mid_y), (100, mid_y), (100, hi), (left, hi)], 1), ([(100, mid_y), (right, mid_y), (right, hi), (100, hi)], 0)]
    if division == "per_saltire":
        c = (100, mid_y)
        return [([c, (left, lo), (right, lo)], 0), ([c, (right, lo), (right, hi)], 1), ([c, (right, hi), (left, hi)], 0),
                ([c, (left, hi), (left, lo)], 1)]
    if division == "tierced":
        return _tierced((100, top + (BOTTOM - top) * 0.4))
    if division == "gyronny":
        c = (100, mid_y)
        corners = [(100, lo), (right, lo), (right, mid_y), (right, hi), (100, hi), (left, hi), (left, mid_y), (left, lo)]
        return [([c, corners[i], corners[(i + 1) % 8]], i % 2) for i in range(8)]
    if division in ("paly", "barry"):
        cuts = 6
        parts = []
        for i in range(cuts):
            if division == "paly":
                x0, x1 = W * i / cuts, W * (i + 1) / cuts
                a = edge((x0, lo), (x0, hi), line) if i else [(left, lo), (left, hi)]
                b = edge((x1, lo), (x1, hi), line) if i < cuts - 1 else [(right, lo), (right, hi)]
            else:
                y0, y1 = H * i / cuts, H * (i + 1) / cuts
                a = edge((left, y0), (right, y0), line) if i else [(left, lo), (right, lo)]
                b = edge((left, y1), (right, y1), line) if i < cuts - 1 else [(left, hi), (right, hi)]
            parts.append((a + b[::-1], i % 2))
        return parts
    if division == "bendy":
        step = 340 / 6
        return [([(left + k * step - 120, lo), (left + (k + 1) * step - 120, lo), (left + (k + 1) * step + 160, hi),
                  (left + k * step + 160, hi)], k % 2) for k in range(-1, 9)]
    if division == "chequy":
        size = W / 6
        return [([(i * size, j * size), ((i + 1) * size, j * size), ((i + 1) * size, (j + 1) * size), (i * size, (j + 1) * size)], (i + j) % 2)
                for i in range(6) for j in range(8)]
    return [([(left, lo), (right, lo), (right, hi), (left, hi)], 0)]


def _tierced(c):
    """Tierced in pall: a Y, the top part between its arms."""
    left, right, lo, hi = -20.0, 220.0, -20.0, 260.0
    a, b = (left, c[1] - 120), (right, c[1] - 120)
    return [([c, a, (left, lo), (right, lo), b], 0), ([c, b, (right, hi), (100, hi)], 1), ([c, (100, hi), (left, hi), a], 2)]


def ordinary_shape(ordinary, line, top=0.0):
    left, right, lo, hi = -20.0, 220.0, -20.0, 260.0
    h = BOTTOM - top
    if ordinary == "fess":
        y0, y1 = top + h * 0.34, top + h * 0.56
        return _band((left, y0), (right, y0), (left, y1), (right, y1), line)
    if ordinary == "pale":
        return _band((74, lo), (74, hi), (126, lo), (126, hi), line)
    if ordinary == "bend":
        off = 24 / math.sqrt(2)
        return _band((left + off, top + left - off), (240 + off, top + 240 - off), (left - off, top + left + off), (240 - off, top + 240 + off), line)
    if ordinary == "chevron":
        apex = (100, top + h * 0.24)
        upper = edge((left, apex[1] + 90), apex, line) + edge(apex, (right, apex[1] + 90), line)[1:]
        down = 40
        lower = edge((left, apex[1] + 90 + down), (100, apex[1] + down), line) + edge((100, apex[1] + down), (right, apex[1] + 90 + down), line)[1:]
        return upper + lower[::-1]
    if ordinary == "cross":
        y0, y1 = top + h * 0.33, top + h * 0.53
        return [(76, lo), (124, lo), (124, y0), (right, y0), (right, y1), (124, y1), (124, hi), (76, hi), (76, y1), (left, y1), (left, y0), (76, y0)]
    if ordinary == "saltire":
        c, w = (100, top + h * 0.45), 17
        inner = 24
        pts = []
        for i, (ax, ay) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
            nx, ny = -ay * w / math.sqrt(2), ax * w / math.sqrt(2)
            far = (c[0] + ax * 160, c[1] + ay * 160)
            pts += [(far[0] - nx, far[1] - ny), (far[0] + nx, far[1] + ny)]
            nxt = ((1, -1), (1, 1), (-1, 1), (-1, -1))[i]
            pts.append((c[0] + (ax + nxt[0]) / 2 * inner, c[1] + (ay + nxt[1]) / 2 * inner))
        return pts
    return []


# Where the charges go: (x, share of the field's height, size as a share of it).
_SPOTS = {
    ("plain", 1): [(100, 0.45, 0.62)],
    ("plain", 2): [(100, 0.24, 0.4), (100, 0.68, 0.4)],
    ("plain", 3): [(56, 0.24, 0.4), (144, 0.24, 0.4), (100, 0.67, 0.42)],
    "per_pale": [(52, 0.42, 0.36), (148, 0.42, 0.36)],
    "per_fess": [(100, 0.22, 0.34), (100, 0.72, 0.34)],
    "per_bend": [(140, 0.22, 0.32), (60, 0.64, 0.32)],
    "per_bend_sinister": [(60, 0.22, 0.32), (140, 0.64, 0.32)],
    "per_chevron": [(50, 0.15, 0.26), (150, 0.15, 0.26), (100, 0.68, 0.34)],
    "quarterly": [(50, 0.22, 0.3), (150, 0.22, 0.3), (56, 0.68, 0.27), (144, 0.68, 0.27)],
    "per_saltire": [(30, 0.45, 0.24), (170, 0.45, 0.24)],
    "tierced": [(100, 0.12, 0.22), (48, 0.55, 0.26), (152, 0.55, 0.26)],
    "fess": [(55, 0.16, 0.26), (145, 0.16, 0.26), (100, 0.77, 0.28)],
    "pale": [(38, 0.42, 0.24), (162, 0.42, 0.24)],
    "bend": [(146, 0.2, 0.28), (58, 0.7, 0.28)],
    "chevron": [(44, 0.13, 0.22), (156, 0.13, 0.22), (100, 0.78, 0.28)],
    "cross": [(42, 0.15, 0.2), (158, 0.15, 0.2), (52, 0.72, 0.19), (148, 0.72, 0.19)],
    "saltire": [(100, 0.1, 0.2), (100, 0.82, 0.2)],
}


def spots(arms):
    """The main charges' places on the field: [(x, y, size, which)], which
    "main" or "second" (the 2nd and 3rd quarters)."""
    top = CHIEF if arms["chief"] else 0.0
    h = BOTTOM - top
    if arms["ordinary"] and arms["division"] == "plain":
        table = _SPOTS[arms["ordinary"]]
    elif arms["division"] == "plain":
        table = _SPOTS[("plain", arms["count"])]
    else:
        table = _SPOTS.get(arms["division"], [])
    out = []
    for i, (x, share, size) in enumerate(table):
        which = "second" if arms["division"] == "quarterly" and i in (1, 2) else "main"
        out.append((x, top + share * h, size * h, which))
    if arms["holy"] == "centre":
        return [(100, top + 0.45 * h, 0.56 * h, "holy")]
    if arms["escutcheon"]:  # the inescutcheon takes the middle (engine/heraldry_fit.py makes room round it)
        out = [(x, y, size * 0.85, which) for x, y, size, which in out
               if abs(x - 100) > 20 or abs(y - (top + 0.45 * h)) > 0.3 * h]
    if arms["bordure"]:  # the border takes the edge: what is near it moves in
        out = [(100 + (x - 100) * 0.86, y if y < 120 else 120 + (y - 120) * 0.92, size * 0.86, which) for x, y, size, which in out]
    if arms["canton"]:  # what is beside the canton moves out from under it
        out = [(max(x, 82 + size / 2) if y - size / 2 < 80 else x, y, size, which) for x, y, size, which in out
               if not (x < 90 and y < 90)]
        if arms["division"] == "plain" and not arms["ordinary"] and arms["count"] == 1:
            out = [(112, top + 0.52 * h, 0.48 * h, "main")]
    return out


def _inside(point, polygon):
    x, y = point
    inside = False
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def third(arms):
    """The third tincture of a field tierced: of field2's class, unlike both."""
    pool = ("argent", "or") if metal(arms["field2"]) else ("azure", "gules", "vert", "sable")
    return next(t for t in pool if t not in (arms["field"], arms["field2"]))


def tincture_of(arms, which):
    return (arms["field"], arms["field2"], third(arms))[which]


def under(arms, x, y):
    """The tincture of the field (or ordinary) at a point."""
    shape = ordinary_shape(arms["ordinary"], arms["line"], CHIEF if arms["chief"] else 0.0) if arms["division"] == "plain" else []
    if shape and _inside((x, y), shape):
        return arms["ordinary_tincture"]
    found = arms["field"]
    for points, which in field_parts(arms["division"], arms["line"], CHIEF if arms["chief"] else 0.0):
        if _inside((x, y), points):
            found = tincture_of(arms, which)
    return found


def on(wanted, below, arms):
    """The tincture a charge takes on what is below it (rule of tincture)."""
    if wanted == "ermine":
        wanted = "argent"
    if metal(wanted) != metal(below):
        return wanted
    for other in (arms["field2"], arms["field"], arms["ordinary_tincture"], arms["chief"]):
        if other and other != "ermine" and metal(other) != metal(below):
            return other
    return "sable" if metal(below) else "or"


# --- Drawing ----------------------------------------------------------------------------------

class _Sheet:
    def __init__(self, prefix):
        self.id, self.out, self.defs = prefix, [], []

    def add(self, text):
        self.out.append(text)

    def path(self, d, fill="none", stroke=None, width=1.0, opacity=1.0, blur=0, clip=None):
        parts = [f'<path d="{compact(d)}"' + ("" if fill == "none" and stroke else f' fill="{fill}"')]
        if stroke:
            parts.append(f' stroke="{stroke}" stroke-width="{f_(width)}"')
        if opacity < 1:
            parts.append(f' opacity="{opacity:.2f}"')
        if blur:
            parts.append(f' filter="url(#{self.id}b{blur})"')
        if clip:
            parts.append(f' clip-path="url(#{self.id}{clip})"')
        self.add("".join(parts) + "/>")

    def clip(self, name, d):
        self.defs.append(f'<clipPath id="{self.id}{name}"><path d="{compact(d)}"/></clipPath>')

    def group(self, clip):
        self.add(f'<g clip-path="url(#{self.id}{clip})">')

    def end(self):
        self.add("</g>")


def _paint(tincture):
    return TINCTURES[tincture]


def _ermine(s, points, name):
    """Ermine: silver strewn with black tails, inside the points."""
    s.path(_path(points), fill=_paint("ermine"))
    s.clip(name, _path(points))
    s.group(name)
    s.add(f'<path d="{"".join(_tail(col * 30 + (15 if row % 2 else 0) - 10, row * 30 - 5) for row in range(10) for col in range(8))}" fill="{INK}"/>')
    s.end()


def _tail(x, y):
    dots = "".join(_circle_d(x + dx, y + dy, 2.1) for dx, dy in ((-4, -9), (4, -9), (0, -13)))
    return f"M{x} {y - 6}L{x + 5} {y + 10}L{x} {y + 6}L{x - 5} {y + 10}Z" + dots


def _circle_d(x, y, r):
    arc = f"A{f_(r)} {f_(r)} 0 0 1 "
    return f"M{f_(x - r)} {f_(y)}{arc}{f_(x)} {f_(y - r)}{arc}{f_(x + r)} {f_(y)}{arc}{f_(x)} {f_(y + r)}{arc}{f_(x - r)} {f_(y)}Z"


def _area(s, points, tincture, name):
    if tincture == "ermine":
        _ermine(s, points, name)
    else:
        s.path(_path(points), fill=_paint(tincture))


def charge(s, kind, variant, x, y, size, tincture, below, turn=0.0, flip=False):
    """A charge of its tincture, centred on x, y and size units across."""
    k = size / 100
    fill = _paint(tincture)
    dark = "#8f887d" if tincture == "sable" else INK
    edge_width = max(0.8, 1.7 * min(1.0, k * 1.1))
    for role, d, width in moved(DRAWINGS[kind](variant), x, y, k, turn, flip):
        if role == "f":
            s.path(d, fill=fill, stroke=INK, width=edge_width)
        elif role == "l":
            s.path(d, stroke=dark, width=max(0.5, width))
        elif role == "d":
            s.path(d, fill=dark)
        elif role == "u":
            s.path(d, fill=_paint(below if below != "ermine" else "argent"), stroke=INK, width=edge_width * 0.8)
        elif role == "w":
            s.path(d, fill="#f4f1e8", stroke=INK, width=edge_width * 0.8)
        elif role == "b":
            s.path(d, stroke=INK, width=width + 2 * edge_width)
            s.path(d, stroke=fill, width=width)
        elif role.startswith("s#"):
            s.path(d, stroke=role[1:], width=width)
        else:
            s.path(d, fill=role, stroke=INK, width=edge_width * 0.8)


def emblem(s, deity, x, y, size, below):
    """The god's holy symbol (engine/holy_symbols.py), size units high, its
    middle at x, y."""
    k = size / 34
    shine = "argent" if below == "or" else "or"
    holy_symbols.draw(s, deity or None, _paint(shine), x, y - 17 * k, k)


def _small_shield(shape, cx, cy, k):
    return [(cx + (x - 100) * k, cy + (y - 120) * k) for x, y in outline(shape)]


CANTON = [(-20, -20), (78, -20), (78, 78), (-20, 78)]
BORDURE = 14.0  # how much of the shield the border covers


def chief_line(arms):
    return arms["line"] if arms["division"] == "plain" and not arms["ordinary"] else "straight"


def escutcheon_shape(arms):
    top = CHIEF if arms["chief"] else 0.0
    cy = top + (BOTTOM - top) * 0.45
    return _small_shield(arms["shape"], 100, cy, 0.36), cy


def layout(arms, banner=False):
    """Where every charge and emblem goes and how large it is, so that each
    keeps clear of what it does not belong to (engine/heraldry_fit.py).
    Returns [{"area", "what", "kind", "variant", "deity", "origin", "size",
    "below", "points", "fits"}]: area "field", "chief", "canton" or
    "escutcheon"; what "charge" or "emblem"."""
    return [dict(item) for item in _layout(tuple(sorted(clean(arms).items())), banner)]


@lru_cache(maxsize=256)
def _layout(key, banner):
    from .heraldry_fit import Shape, apart, charge_outline, emblem_outline, margin_for, place

    arms = dict(key)
    frame = Shape(outline(arms["shape"], banner))
    edge_of = [(frame, BORDURE if arms["bordure"] else 0.0)]
    top = CHIEF if arms["chief"] else 0.0
    crown = [Shape([(-60, -90), (260, -90), (260, 6), (-60, 6)])] if arms["crown"] and not banner else []
    chief = Shape(edge((-20, CHIEF), (220, CHIEF), chief_line(arms)) + [(220, -60), (-20, -60)]) if arms["chief"] else None
    canton = Shape(CANTON) if arms["canton"] else None
    small = Shape(escutcheon_shape(arms)[0]) if arms["escutcheon"] else None
    band = Shape(ordinary_shape(arms["ordinary"], arms["line"], top)) if arms["division"] == "plain" and arms["ordinary"] else None
    parts = field_parts(arms["division"], arms["line"], top) if arms["division"] != "plain" else []
    obstacles = [shape for shape in (chief, canton, small, band) if shape] + crown

    def item(area, what, x, y, size, below, within, outside, kind="", variant=0):
        outline_, unit = (emblem_outline(arms["deity"]), 34.0) if what == "emblem" else (charge_outline(kind, variant), 100.0)
        got, origin, points, fits = place(outline_, unit, x, y, size, within, outside)
        if not fits:  # arms edited by hand may be crowded: smaller still, or not at all
            got, origin, points, fits = place(outline_, unit, x, y, size, within, outside, smallest=0.25)
        return {"area": area, "what": what, "kind": kind, "variant": variant, "deity": arms["deity"], "origin": origin,
                "size": got, "below": below, "points": points, "fits": fits, "x": x, "y": y, "within": within, "outside": outside}

    items = []
    for x, y, size, which in spots(arms):
        within = list(edge_of)
        below = under(arms, x, y)
        if which == "holy":  # over all: across the field's partitions and any band
            items.append(item("field", "emblem", x, y, size * 0.8, below, within, [o for o in obstacles if o is not band]))
            continue
        for points, _which in parts[::-1]:
            if _inside((x, y), points):
                within.append((Shape(points), 0.0))
                break
        kind, variant = (arms["charge"], arms["variant"]) if which == "main" else (arms["second"], arms["second_variant"])
        items.append(item("field", "charge", x, y, size, below, within, obstacles, kind, variant))
    if chief:
        places = {1: [100], 2: [62, 138], 3: [45, 100, 155]}.get(arms["chief_count"], [])
        if arms["holy"] == "chief" and 100 not in places:
            places = sorted(places + [100])
        within = edge_of + [(chief, 0.0)]
        size = CHIEF * (0.9 if len(places) == 1 else 0.82)
        for x in places:
            if arms["holy"] == "chief" and x == 100:
                items.append(item("chief", "emblem", x, CHIEF / 2, CHIEF * 0.78, arms["chief"], within, crown))
            else:
                items.append(item("chief", "charge", x, CHIEF / 2, size, arms["chief"], within, crown, arms["second"], arms["second_variant"]))
    if canton:
        within = edge_of + [(canton, 0.0)]
        if arms["holy"] == "canton":
            items.append(item("canton", "emblem", 39, 39, 56, arms["canton"], within, crown))
        else:
            items.append(item("canton", "charge", 39, 39, 56, arms["canton"], within, crown, arms["second"], arms["second_variant"]))
    if small:
        cy = escutcheon_shape(arms)[1]
        within = [(small, 0.0)]
        if arms["holy"] == "inescutcheon":
            items.append(item("escutcheon", "emblem", 100, cy - 4, 56, arms["escutcheon"], within, ()))
        else:
            kind, variant = (arms["charge"], arms["variant"]) if arms["division"] in PATTERNED else (arms["second"], arms["second_variant"])
            items.append(item("escutcheon", "charge", 100, cy - 4, 56, arms["escutcheon"], within, (), kind, variant))

    # Neighbours keep apart: the larger of two that come too close shrinks.
    for _round in range(30):
        crowded = [(a, b) for i, a in enumerate(items) for b in items[i + 1:]
                   if not apart(a["points"], b["points"], margin_for(min(a["size"], b["size"])))]
        if not crowded:
            break
        for a, b in crowded:
            larger = a if a["size"] >= b["size"] else b
            redone = item(larger["area"], larger["what"], larger["x"], larger["y"], larger["size"] * 0.93, larger["below"],
                          larger["within"], larger["outside"], larger["kind"], larger["variant"])
            larger.update(redone)
    return tuple(tuple(sorted((key, value) for key, value in one.items() if key not in ("within", "outside"))) for one in items)


def _draw_item(s, arms, one):
    if not one["fits"]:  # no room for it without overlapping something
        return
    x, y = one["origin"]
    if one["what"] == "emblem":
        emblem(s, one["deity"], x, y, one["size"], one["below"])
    else:
        charge(s, one["kind"], one["variant"], x, y, one["size"], on(arms["tincture"], one["below"], arms), one["below"])


def _field(s, arms, frame, banner=False):
    """Everything inside the shield or banner, clipped to it."""
    top = CHIEF if arms["chief"] else 0.0
    placed = layout(arms, banner)
    for i, (points, which) in enumerate(field_parts(arms["division"], arms["line"], top)):
        _area(s, points, tincture_of(arms, which), f"e{i}")
    if arms["division"] == "plain" and arms["ordinary"]:
        shape = ordinary_shape(arms["ordinary"], arms["line"], top)
        _area(s, shape, arms["ordinary_tincture"], "eo")
        s.path(_path(shape), stroke=INK, width=1.2)
    elif arms["division"] != "plain":
        for points, which in field_parts(arms["division"], arms["line"], top):
            if which:
                s.path(_path(points), stroke=INK, width=1.0, opacity=0.6)
    if arms["diaper"]:
        _diaper(s)
    for one in placed:
        if one["area"] == "field":
            _draw_item(s, arms, one)
    if arms["chief"]:
        line = chief_line(arms)
        band = edge((-20, CHIEF), (220, CHIEF), line) + [(220, -20), (-20, -20)]
        _area(s, band, arms["chief"], "ec")
        s.path(_path(edge((-20, CHIEF), (220, CHIEF), line), False), stroke=INK, width=1.4)
    if arms["canton"]:
        _area(s, CANTON, arms["canton"], "en")
        s.path(_path([(-20, 78), (78, 78), (78, -20)], False), stroke=INK, width=1.4)
    if arms["escutcheon"]:
        small, _cy = escutcheon_shape(arms)
        _area(s, small, arms["escutcheon"], "es")
        s.path(_path(small), stroke=INK, width=1.6)
    for one in placed:
        if one["area"] != "field":
            _draw_item(s, arms, one)


def _diaper(s):
    """A faint lattice with dots, as painters gave rich arms."""
    lines = "".join(f"M{x} -20L{x + 280} 260" for x in range(-280, 220, 26)) + "".join(f"M{x} -20L{x - 280} 260" for x in range(-20, 480, 26))
    s.path(lines, stroke="#000000", width=0.8, opacity=0.12)
    dots = "".join(_circle_d(x + (13 if (y // 26) % 2 else 0), y, 1.6) for x in range(-13, 220, 26) for y in range(0, 260, 26))
    s.path(dots, fill="#ffffff", opacity=0.28)


def _bordure(s, arms, points):
    s.path(_path(points), stroke=INK, width=31, clip="sh")
    s.path(_path(points), stroke=_paint(arms["bordure"]), width=28, clip="sh")
    if arms["roundels"]:
        ring = _inset(points, 7)
        lengths = [0.0]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            lengths.append(lengths[-1] + math.dist(a, b))
        count = 12
        shine = on("or", arms["bordure"], {"field": arms["bordure"], "field2": "", "ordinary_tincture": "", "chief": ""})
        for i in range(count):
            at = lengths[-1] * (i + 0.5) / count
            j = max(n for n in range(len(ring)) if lengths[n] <= at)
            a, b = ring[j], ring[(j + 1) % len(ring)]
            t = (at - lengths[j]) / max(1e-6, lengths[j + 1] - lengths[j])
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            s.path(_circle_d(x, y, 4.6), fill=_paint(shine), stroke=INK, width=0.9)


def _inset(points, by):
    """The outline moved inwards (for a convex outline)."""
    cx = sum(x for x, _ in points) / len(points)
    cy = sum(y for _, y in points) / len(points)
    out = []
    for i, (x, y) in enumerate(points):
        a, b = points[i - 1], points[(i + 1) % len(points)]
        nx, ny = -(b[1] - a[1]), b[0] - a[0]
        length = math.hypot(nx, ny) or 1
        nx, ny = nx / length, ny / length
        if (cx - x) * nx + (cy - y) * ny < 0:
            nx, ny = -nx, -ny
        out.append((x + nx * by, y + ny * by))
    return out


def _gloss(s, points):
    """A little light from the top left and shade along the edge."""
    s.path(_path(points), stroke="#000000", width=12, opacity=0.16, blur=4, clip="sh")
    s.add(f'<ellipse cx="62" cy="58" rx="58" ry="46" fill="#ffffff" opacity="0.20" filter="url(#{s.id}b18)" clip-path="url(#{s.id}sh)"/>')


# --- Outer ornaments --------------------------------------------------------------------------

STONE, STONE_EDGE, GOLD, GOLD_EDGE = "#bdb2a0", "#5c5244", "#e3b23c", "#6b4c12"


def _crown(s, towers, gold):
    """A mural crown: a wall with towers, sitting on the shield."""
    face, edge_colour = (GOLD, GOLD_EDGE) if gold else (STONE, STONE_EDGE)
    wall = _path([(22, 4), (178, 4), (172, -18), (28, -18)])
    s.path(wall, fill=face, stroke=edge_colour, width=1.6)
    s.path("M26 -7L174 -7" + "".join(f"M{x} -18L{x} -7M{x + 12} -7L{x + 12} 4" for x in range(36, 170, 24)), stroke=edge_colour, width=0.8)
    for i in range(towers):
        x = 38 + i * (124 / (towers - 1))
        tall = 30 if i == towers // 2 and towers % 2 else 24
        top = -18 - tall
        body = [(x - 10, -18), (x - 10, top + 6), (x - 12, top + 6), (x - 12, top - 2), (x - 6.5, top - 2), (x - 6.5, top + 2),
                (x - 2.5, top + 2), (x - 2.5, top - 2), (x + 2.5, top - 2), (x + 2.5, top + 2), (x + 6.5, top + 2), (x + 6.5, top - 2),
                (x + 12, top - 2), (x + 12, top + 6), (x + 10, top + 6), (x + 10, -18)]
        s.path(_path(body), fill=face, stroke=edge_colour, width=1.5)
        s.path(f"M{f_(x - 2.6)} {f_(-18)}L{f_(x - 2.6)} {f_(top + 16)}A2.6 2.6 0 0 1 {f_(x + 2.6)} {f_(top + 16)}L{f_(x + 2.6)} -18Z",
               fill="#2a241d")
        s.path(f"M{f_(x - 10)} {f_(top + 10)}L{f_(x + 10)} {f_(top + 10)}", stroke=edge_colour, width=0.7)
    s.path("M30 -16L170 -16", stroke=mix(face, "#ffffff", 0.5), width=1.2, opacity=0.6)


def _branches(s, kind):
    """Two branches round the shield, tied below it with a ribbon."""
    from .jewellery import leaf

    green = {"laurel": "#4c7a35", "oak": "#5f7f2f", "palm": "#3f8a4a"}[kind]
    stem = [(96, 256), (44, 244), (2, 206), (-22, 150), (-28, 90), (-20, 40)]
    for side in (-1, 1):
        line = stem if side < 0 else [(W - x, y) for x, y in stem]
        s.path(smooth(line), stroke=tint(green, 0.55), width=3.4)
        for i in range(1, 15 if kind != "palm" else 22):
            share = i / (15 if kind != "palm" else 22)
            n = share * (len(line) - 1)
            j = min(int(n), len(line) - 2)
            t = n - j
            x = line[j][0] + (line[j + 1][0] - line[j][0]) * t
            y = line[j][1] + (line[j + 1][1] - line[j][1]) * t
            ahead = math.atan2(line[j + 1][1] - line[j][1], line[j + 1][0] - line[j][0])
            for out in (-1, 1):
                # leaf() hangs down at turn 0: turn it along the stem, then out to its side.
                turn = ahead - math.pi / 2 + out * (0.75 if kind != "palm" else 1.1)
                size = (9 if kind == "laurel" else 10 if kind == "oak" else 13) * (1.1 - share * 0.35)
                leaf(s, x, y, size, green if out > 0 else tint(green, 0.85), turn)
            if kind == "oak" and i % 4 == 2:
                s.path(_circle_d(x + side * 6, y + 4, 3.4), fill="#a87a3a", stroke="#4a3418", width=0.8)
                s.path(f"M{f_(x + side * 6 - 3.6)} {f_(y + 2.6)}L{f_(x + side * 6 + 3.6)} {f_(y + 2.6)}", stroke="#4a3418", width=1.6)
    ribbon = "#a82a2e"
    s.path("M100 252L74 270L80 256L66 254ZM100 252L126 270L120 256L134 254Z", fill=ribbon, stroke=tint(ribbon, 0.45), width=1.1)
    s.path(_circle_d(100, 252, 6), fill=ribbon, stroke=tint(ribbon, 0.45), width=1.1)


def _crozier():
    return [("b", "M0 50L0 -26Q0 -48 -18 -46Q-32 -42 -28 -28Q-24 -18 -14 -24", 5)]


def _anchor():
    """A slim anchor, its ring and stock above the shield, its flukes below."""
    return [("b", "M0 -40L0 50M-13 -36L13 -36M-16 38Q0 58 16 38M-16 38L-20 32M16 38L20 32", 4.5),
            ("b", "M-4.5 -49A4.5 4.5 0 1 1 4.5 -49A4.5 4.5 0 1 1 -4.5 -49", 2.6)]


def _key():
    """A slim key, its ring bow above the shield, its bit below."""
    return [("b", "M0 -31L0 50M-7 -26L7 -26M0 29L14 29L14 49L0 49M0 39L9 39", 4.5),
            ("b", "M-10 -42A10 10 0 1 1 10 -42A10 10 0 1 1 -10 -42", 4.2)]


def _behind(s, kind):
    """Two things crossed behind the shield."""
    tincture = {"swords": "argent", "keys": "or", "anchors": "argent", "croziers": "or"}[kind]
    for turn in (-38, 38):
        if kind != "swords":
            drawing = {"croziers": _crozier, "anchors": _anchor, "keys": _key}[kind]()
            for role, d, width in moved(drawing, 100, 122, 3.4, turn, turn > 0):
                s.path(d, stroke=INK, width=width + 3.4)
                s.path(d, stroke=_paint(tincture), width=width)
            continue
        charge(s, "sword", 0, 100, 122, 350, tincture, "azure", turn, turn > 0)


# --- The whole picture ------------------------------------------------------------------------

def svg(arms, banner=False, prefix="arms", width=None):
    """The arms as an SVG picture: a shield with its outer ornaments, or a
    banner on its pole (the field alone, as banners show it)."""
    arms = clean(arms)
    s = _Sheet(prefix)
    points = outline(arms["shape"], banner)
    s.clip("sh", _path(points))
    if banner:
        box = (-24, -34, 248, 312)
        s.path("M-14 -12L214 -12", stroke=INK, width=7)
        s.path("M-14 -12L214 -12", stroke="#8a5a2b", width=4.4)
        for x in (-16, 216):
            s.path(_circle_d(x, -12, 6), fill=GOLD, stroke=GOLD_EDGE, width=1.2)
        s.path("M100 -12L100 -30M70 -12L100 -30L130 -12", stroke="#6b4a2a", width=1.6)
    else:
        box = ornaments.box(arms, (-48, -66, 296, 346))
        if arms["behind"]:
            _behind(s, arms["behind"])
        if arms["branches"]:
            _branches(s, arms["branches"])
        colour, shine = _two_tinctures(arms)
        if arms["mantling"]:
            ornaments.mantling(s, _paint(colour), _paint(shine))
    s.group("sh")
    _field(s, arms, points, banner)
    if arms["bordure"]:
        _bordure(s, arms, points)
    s.end()
    _gloss(s, points)
    s.path(_path(points), stroke=INK, width=3)
    if banner:
        if arms["shape"] == "round":  # a fringe along the straight bottom
            s.path("".join(f"M{x} 236L{x} 248" for x in range(4, 200, 6)), stroke=GOLD_EDGE, width=2)
            s.path("".join(f"M{x} 236L{x} 247" for x in range(4, 200, 6)), stroke=GOLD, width=1.2)
        s.path("M0 0L200 0", stroke=INK, width=3)
        for x in range(10, 200, 30):
            s.path(f"M{x} -12L{x} 4", stroke=INK, width=3.2)
            s.path(f"M{x} -12L{x} 4", stroke="#d6c7a1", width=1.6)
    elif arms["crown"]:
        _crown(s, arms["crown"], arms["crown_gold"])
    if not banner and arms["helmet"]:
        colour, shine = _two_tinctures(arms)
        ornaments.helmet(s, arms["helmet"])
        if arms["crest"] or arms["mantling"]:
            ornaments.torse(s, _paint(colour), _paint(shine))
        if arms["crest"]:
            ornaments.crest(s, arms["crest"], _paint(colour), _paint(shine), arms["charge"], arms["variant"],
                            lambda sheet, kind, variant, x, y, size: charge(sheet, kind, variant, x, y, size, shine, colour))
    if not banner and arms["supporters"]:
        ornaments.supporters(s, arms["supporters"])
    size = f' width="{width}" height="{round(width * box[3] / box[2])}"' if width else ""
    defs = "".join(f'<filter id="{prefix}b{b}" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="{b}"/></filter>'
                   for b in (4, 18)) + "".join(s.defs)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(f_(v) for v in box)}"{size} fill="none" '
            f'stroke-linecap="round" stroke-linejoin="round"><defs>{defs}</defs>{"".join(s.out)}</svg>')


def _two_tinctures(arms):
    """The arms' colour and metal, for mantling and torse: of the field and
    what stands on it."""
    pair = [arms["field"], arms["field2"], arms["tincture"]]
    colour = next((t for t in pair if not metal(t)), "gules")
    shine = next((t for t in pair if metal(t)), "argent")
    return colour, "argent" if shine == "ermine" else shine


class _Moved:
    """Draws on another sheet (a portrait's), the shield's units moved to x, y
    and grown k times: the arms small on a tabard or a badge."""

    def __init__(self, sheet, x, y, k, name):
        self.sheet, self.x, self.y, self.k, self.name = sheet, x, y, k, name
        self.id = sheet.id

    def path(self, d, fill="none", stroke=None, width=1.0, opacity=1.0, blur=0, clip=None):
        self.sheet.path(transform(d, self.x, self.y, self.k), fill=fill, stroke=stroke, width=width * self.k, opacity=opacity,
                        clip=self.name + clip if clip else None)

    def add(self, text):
        pass  # ermine's tails and the gloss: too fine at this size

    def clip(self, name, d):
        self.sheet.clip(self.name + name, transform(d, self.x, self.y, self.k))

    def group(self, clip):
        self.sheet.group(self.name + clip)

    def end(self):
        self.sheet.end()


def badge(sheet, arms, x, y, height, name="town"):
    """The arms drawn small on another sheet: the shield, its field and
    charges, without crown, branches or what lies behind. x, y: the middle of
    the shield's top edge; height: the shield's height."""
    arms = clean(arms)
    k = height / H
    s = _Moved(sheet, x - 100 * k, y, k, name)
    points = outline(arms["shape"])
    s.clip("sh", _path(points))
    s.group("sh")
    _field(s, arms, points)
    if arms["bordure"]:
        _bordure(s, arms, points)
    s.end()
    s.path(_path(points), stroke=INK, width=5)

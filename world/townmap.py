"""The town map of a settlement: geometry from engine/townmap.py, stored on
the settlement, drawn as SVG with a legend and click information.

The geometry follows the districts (and through them the settlement's
inputs): it is made again whenever the districts are, and kept otherwise,
so hand edits (renamed districts and streets, moved households) change the
labels and the click information, never the drawing.
"""
import hashlib
import json
import math
from collections import Counter

from django.db.models import Count
from django.urls import reverse
from django.utils.html import escape
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from engine import harbour as harbours
from engine.townmap import MAP_VERSION, SPACING, assign_homes, build_map
from engine.house_descriptions import describe
from engine.landmarks import STALL, covers, plan_places
from engine.townplots import METRES, house_shape
from rules.map_symbols import SYMBOLS
from rules.models import BusinessType

from .districts import ensure_districts
from .race_buildings import stage_of
from .map_symbols import rescale_markers
from .marks import MAP_KINDS, business_mark_key, settle as settle_marks
from .models import Business, MarkKind, Office, Person, Presence, Settlement, Street

# Fill colours of the district types; a type added in the rules editor gets
# one from its slug.
TYPE_COLOURS = {
    "market": "#e9c46a", "castle": "#9d8f84", "patrician": "#c9a3b8", "merchant": "#dcae7c",
    "craft": "#b5bd8f", "temple": "#d8c3e6", "docks": "#8fb3a3", "warehouse": "#c2b29b",
    "garrison": "#b48a6a", "university": "#a3bfdc", "slums": "#b9a48a", "suburb": "#e3c9a8",
    "common": "#e2d2b0", "racial-quarter": "#e3a587",
}
FARM_COLOURS = ("#dfe3c3", "#d6ddb6", "#e6e6c8", "#cfd8ae")
WATER = "#a9c7d8"
STREET = "#efe6d2"
INK = "#4a3b2c"
INSET = 0.07 * SPACING  # half the width of the streets between cells
PAVED = "#e8dec8"
QUAY = "#cfc4ad"
GROUNDS = {"yard": "#d9c9a3", "kitchen": "#cdd39c", "garden": "#b3cb8a"}
COURTS = {True: "#bfd297", False: "#ddcfaa"}
SPACE_FILLS = {"square": PAVED, "market": PAVED, "green": "#c6d89e", "park": "#b4cd8c", "garden": "#bfd39a"}
STALL_COLOURS = ("#c8553d", "#e0a458", "#5b8e7d", "#8c6a9e", "#d4b483")


def type_colour(slug):
    if slug in TYPE_COLOURS:
        return TYPE_COLOURS[slug]
    hue = int(hashlib.sha256(slug.encode()).hexdigest()[:4], 16) % 360
    return f"hsl({hue}, 35%, 72%)"


def map_fingerprint(settlement):
    return hashlib.sha256(json.dumps([settlement.districts_fingerprint, MAP_VERSION,
                                      settlement.layout_options or {}], sort_keys=True).encode()).hexdigest()


SEAT_MOST = 3  # at most so many seat buildings of one type in a district get a block of their own


def seat_business_types():
    """The business types where leading figures sit (rules.Role.businesses of
    importance 1, as on the settlement page) that get a large building
    (engine/townplots.py SEAT_SIZES)."""
    from engine.townplots import SEAT_SIZES
    from rules.models import Role

    types = set()
    for businesses in Role.objects.filter(importance=1).values_list("businesses", flat=True):
        types.update(businesses or ())
    return types & set(SEAT_SIZES)


def people_buildings(settlement):
    """{type slug: (stage, in a park, symbol, race name)} of the peoples'
    buildings here (engine/race_buildings.py)."""
    from .previews import race_stages

    stages = race_stages(settlement)
    return {slug: (stages[slug][1], park, symbol, race) for slug, park, symbol, race in
            BusinessType.objects.filter(slug__in=stages).values_list(
                "slug", "park", "symbol", "race__name").order_by("race__name", "slug")}


def trade_leanings():
    """{type slug: {"placement", "group", "nuisance"}}: where each trade's
    businesses go on the map (engine/townmap.py _pull)."""
    return {slug: {"placement": placement, "group": group, "nuisance": nuisance}
            for slug, placement, group, nuisance in BusinessType.objects.values_list(
                "slug", "placement", "trade_group", "nuisance")}


def sea_trades(settlement):
    """{type slug: count} of the businesses that live from the water (trade
    group maritime), from the districts' planned counts: there before the
    people are."""
    kinds = set(BusinessType.objects.filter(trade_group="maritime").values_list("slug", flat=True))
    counts = Counter()
    for businesses in settlement.districts.values_list("businesses", flat=True):
        counts.update({slug: n for slug, n in (businesses or {}).items() if slug in kinds and n})
    return counts


def ensure_map(settlement):
    """The settlement's map geometry, made (and stored) when missing or when
    the districts it was drawn for have changed."""
    ensure_districts(settlement)
    fingerprint = map_fingerprint(settlement)
    if settlement.map_fingerprint == fingerprint and settlement.map_data:
        return settlement.map_data
    from .generation import GENERATION_LIMIT

    peoples = {slug: {"size": stage.get("map", "large"), "park": park} for slug, (stage, park, *_rest)
               in people_buildings(settlement).items()}
    seat_types = seat_business_types()
    districts = [{"number": d.number, "ring": d.ring, "angle": d.angle, "adults": d.adults, "wealth": d.wealth,
                  "businesses": d.business_total, "type": d.district_type.slug,
                  "waterfront": d.district_type.waterfront,
                  "seats": [slug for slug in [*sorted(seat_types), *sorted(peoples)] for _k in range(min(SEAT_MOST,
                                                                                    (d.businesses or {}).get(slug, 0)))]}
                 for d in settlement.districts.select_related("district_type")]
    streets = list(Street.objects.filter(district__settlement=settlement)
                   .values_list("district__number", "business_type__slug"))
    # Buildings only where the people can be generated (step 6).
    layout = dict(settlement.layout or {})
    if not districts:
        # A village has no planned layout: only the owner's choices.
        options = settlement.layout_options or {}
        layout["walled"] = options.get("walls") == "walled"
        if options.get("gates"):
            layout["gates"] = options["gates"]
    else:
        layout["harbour"] = harbours.plan(settlement.tag_set, sum(sea_trades(settlement).values()),
                                           settlement.population)
    layout["peoples"] = peoples
    data = build_map(settlement.seed, districts, layout, streets, settlement.population,
                     lots=settlement.population <= GENERATION_LIMIT,
                     businesses=settlement.businesses.count() if not districts else 0,
                     trades=trade_leanings())
    # update() instead of save(), so "last changed" does not move.
    Settlement.objects.filter(pk=settlement.pk).update(map_data=data, map_fingerprint=fingerprint)
    rescale_markers(settlement, settlement.map_data, data)
    settlement.map_data, settlement.map_fingerprint = data, fingerprint
    settle_marks(settlement, MAP_KINDS)  # bookmarked buildings and places
    return data


def ensure_homes(settlement, data):
    """Who lives and works in which building: {lot index: {"b", "h"}},
    remade whenever the people, their households or districts, or the
    businesses' places have changed. Empty without people or lots."""
    if not data.get("lots"):
        return {}
    people = list(Person.records.filter(settlement=settlement, presence=Presence.RESIDENT)
                  .exclude(household=None).order_by("index")
                  .values_list("pk", "household", "district__number", "wealth_gp"))
    if not people:
        return {}
    rows = list(settlement.businesses.order_by("pk").values_list(
        "pk", "district__number", "street__district__number", "street__business_type__slug", "owner_id",
        "business_type__slug"))
    fingerprint = hashlib.sha256(json.dumps([
        settlement.map_fingerprint, [p[1:3] for p in people], [r[:4] for r in rows], [r[4] for r in rows],
    ], default=str).encode()).hexdigest()
    stored = settlement.homes_data or {}
    if stored.get("fingerprint") == fingerprint:
        return {int(i): home for i, home in stored["lots"].items()}
    lines = {(s["d"], s["trade"]): s["points"] for s in data["streets"]}
    households, owner_of = {}, {}
    person_household = {pk: (household, district) for pk, household, district, _w in people}
    for pk, household, district, wealth in people:
        row = households.setdefault(household, {"id": household, "d": district, "wealth": 0.0, "business": None})
        row["wealth"] += float(wealth or 0)
    businesses = []
    leanings = trade_leanings()
    for pk, district, street_district, street_trade, owner, kind in rows:
        businesses.append({"id": pk, "d": district, "type": kind, **leanings.get(kind, {}),
                           "street": lines.get((street_district, street_trade)) if street_trade else None})
        if owner in person_household:
            household, home_district = person_household[owner]
            if home_district == district and households[household]["business"] is None:
                households[household]["business"] = pk
    order = sorted(households.values(), key=lambda h: (h["wealth"], h["id"]))
    for k, row in enumerate(order):
        row["rank"] = k / max(1, len(order) - 1)
    homes = assign_homes(settlement.seed, data["lots"], businesses, list(households.values()))
    Settlement.objects.filter(pk=settlement.pk).update(homes_data={
        "fingerprint": fingerprint, "lots": {str(i): home for i, home in homes.items()}})
    settlement.homes_data = {"fingerprint": fingerprint, "lots": homes}
    return homes


# --- drawing ------------------------------------------------------------------------------

def _n(value):
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _pt(x, y):
    return f"{_n(x)},{_n(-y)}"  # the map is mathematical, SVG has y downwards


def _poly(points):
    return "M" + "L".join(_pt(x, y) for x, y in points) + "Z"


def _line(points):
    return "M" + "L".join(_pt(x, y) for x, y in points)


def _inset(points, by):
    """Shrink a (convex) cell towards its middle: blocks with streets
    between them."""
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    out = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        length = (dx * dx + dy * dy) ** 0.5
        k = max(0.0, 1 - by / length) if length else 0
        out.append((cx + dx * k, cy + dy * k))
    return out


def _bridge_length(river, x, y, angle):
    """How long a bridge is drawn: bank to bank along its road, which may
    cross the river at a slant, and a little beyond."""
    if not river:
        return SPACING * 0.9
    points = river["points"]
    (x1, y1), (x2, y2) = min(zip(points, points[1:]), key=lambda s: math.dist(
        ((s[0][0] + s[1][0]) / 2, (s[0][1] + s[1][1]) / 2), (x, y)))
    slant = abs(math.sin(math.radians(angle) - math.atan2(y2 - y1, x2 - x1)))
    return river["width"] * min(1.8, 1 / max(slant, 0.1) + 0.15)


def render_svg(data, districts, street_names, homes=None, titles=None, seed=0, places=None):
    """The map as an SVG text. districts: {number: District} (with
    district_type); street_names: {(district number, trade slug): (name,
    trade name, count)}; homes: {lot index: {"b", "h"}} (ensure_homes);
    titles: {lot index: hover text}; places: the open places' names and
    landmarks (open_places), in the order of data["spaces"] then the main
    market."""
    homes = homes or {}
    titles = titles or {}
    lots_of = {}
    for i, lot in enumerate(data.get("lots") or ()):
        lots_of.setdefault(lot["d"], []).append(i)
    vertices = data["vertices"]
    radius = data["radius"]

    def pts(ids):
        return [vertices[i] for i in ids]

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" class="town-map" id="town-map" '
           f'viewBox="{_n(-radius)} {_n(-radius)} {_n(2 * radius)} {_n(2 * radius)}" '
           f'data-radius="{_n(radius)}" data-town="{_n(data["town_radius"])}" role="img" aria-label="{escape(_("Town map"))}">']
    # Every symbol, also those the script draws (businesses, markers).
    out.append("<defs>" + "".join(
        f'<symbol id="icon-{key}" viewBox="0 0 10 10"><path fill-rule="evenodd" d="{path}"/></symbol>'
        for key, (_name, path) in SYMBOLS.items()) + "</defs>")
    out.append(f'<defs><clipPath id="map-clip"><circle r="{_n(radius)}"/></clipPath></defs>')
    out.append('<g clip-path="url(#map-clip)">')
    out.append(f'<rect x="{_n(-radius)}" y="{_n(-radius)}" width="{_n(2 * radius)}" height="{_n(2 * radius)}" '
               f'fill="{FARM_COLOURS[0]}"/>')

    # Farmland and water.
    farms, water = [], []
    for index, cell in enumerate(data["cells"]):
        if cell["k"] == "farm":
            farms.append(f'<path d="{_poly(_inset(pts(cell["v"]), INSET * 0.6))}" '
                         f'fill="{FARM_COLOURS[index % len(FARM_COLOURS)]}"/>')
        elif cell["k"] == "water":
            water.append(_poly(pts(cell["v"])))
    out.append('<g class="map-farmland">' + "".join(farms) + "</g>")
    if water:
        out.append(f'<path class="map-water" d="{"".join(water)}" fill="{WATER}" stroke="{WATER}" '
                   f'stroke-width="0.6"/>')

    # The town: a street-coloured ground, blocks per district on top.
    ground = [_poly(pts(c["v"])) for c in data["cells"] if c["k"] in ("town", "plaza")]
    out.append(f'<path d="{"".join(ground)}" fill="{STREET}" stroke="{STREET}" stroke-width="0.4"/>')
    by_district = {}
    for cell in data["cells"]:
        if cell["k"] in ("town", "plaza"):
            by_district.setdefault(cell["d"], []).append(cell)
    for number, cells in sorted(by_district.items(), key=lambda item: (item[0] is None, item[0] or 0)):
        district = districts.get(number)
        colour = type_colour(district.district_type.slug) if district else TYPE_COLOURS["common"]
        has_lots = bool(lots_of.get(number))
        blocks = "".join(
            "".join(_poly(block) for block in c["b"]) if "b" in c else _poly(_inset(pts(c["v"]), INSET))
            for c in cells if c["k"] == "town" or "b" in c)
        # A plaza with a ring of blocks is the market square inside them.
        plaza = "".join(_poly(data["market"]["p"]) if "b" in c else _poly(_inset(pts(c["v"]), INSET))
                        for c in cells if c["k"] == "plaza")
        if district:
            title = f"{district.name} ({district.district_type.name})"
            out.append(f'<g class="map-district" data-d="{number}" tabindex="0"><title>{escape(title)}</title>')
        else:
            out.append('<g class="map-district">')
        if blocks:
            # With houses the blocks are the ground between them.
            out.append(f'<path d="{blocks}" fill="{colour}"{' opacity="0.35"' if has_lots else ""}/>')
        if has_lots:
            out += _houses(data, number, colour, homes, titles, seed, district.wealth if district else 50)
        if plaza:
            out.append(f'<path class="map-plaza" d="{plaza}" fill="{PAVED}" stroke="{colour}" '
                       f'stroke-width="0.3"/>')
        out.append("</g>")

    out += _open_spaces(data, places)
    # The seats' numbers, as in the legend's list.
    for i, n in seat_numbers(data).items():
        q = data["lots"][i]["q"]
        x, y = sum(q[0::2]) / 4, sum(q[1::2]) / 4
        out.append(f'<text class="map-label map-seat-number" data-i="{i}" x="{_n2(x)}" y="{_n2(-y)}" '
                   f'font-size="2.2" text-anchor="middle" dominant-baseline="central">{n}</text>')

    if data.get("river"):
        out.append(f'<path class="map-river" d="{_line(data["river"]["points"])}" fill="none" stroke="{WATER}" '
                   f'stroke-width="{_n(data["river"]["width"])}" stroke-linecap="round" stroke-linejoin="round"/>')

    out += _harbour(data, places)

    # District borders: edges between cells of different districts.
    owner = {}
    for cell in data["cells"]:
        if cell["k"] in ("town", "plaza") and cell["d"] is not None:
            poly = cell["v"]
            for a, b in zip(poly, poly[1:] + poly[:1]):
                owner.setdefault((min(a, b), max(a, b)), set()).add(cell["d"])
    borders = [_line(pts(edge)) for edge, numbers in owner.items() if len(numbers) > 1]
    if borders:
        out.append(f'<path class="map-borders" d="{"".join(borders)}" fill="none" stroke="{INK}" '
                   f'stroke-width="0.35" stroke-dasharray="1.2 0.8" opacity="0.6"/>')

    # Trade streets, main roads, country roads.
    for street in data["streets"]:
        name, trade, count = street_names.get((street["d"], street["trade"]), (None, None, None))
        if not name:
            continue
        tip = _("%(street)s: %(count)s %(trade)s") % {"street": name, "count": count, "trade": trade}
        out.append(f'<path class="map-street" data-d="{street["d"]}" d="{_line(street["points"])}">'
                   f'<title>{escape(tip)}</title></path>')
    # Where houses are drawn, roads, bridges, walls and gates keep to the
    # width of the streets, so they cover no buildings.
    fine = " is-fine" if data.get("lots") else ""
    if data["country_roads"]:
        out.append(f'<path class="map-road map-country-road{fine}" d="'
                   + "".join(_line(pts(p)) for p in data["country_roads"]) + '"/>')
    harbour = data.get("harbour") or {}
    roads = data["roads"] + ([harbour["road"]] if harbour.get("road") else [])
    if roads:
        out.append(f'<path class="map-road{fine}" d="' + "".join(_line(pts(p)) for p in roads) + '"/>')
    deep, tower, gate = (0.76, 0.42, 0.4) if fine else (1.4, 0.7, 0.9)
    for x, y, angle in data["bridges"]:
        width = _bridge_length(data["river"], x, y, angle)
        out.append(f'<rect class="map-bridge{fine}" x="{_n(-width / 2)}" y="{-deep / 2}" width="{_n(width)}" height="{deep}" '
                   f'transform="translate({_pt(x, y)}) rotate({_n(-angle)})"/>')

    # Walls, towers, gates.
    wall = data.get("wall")
    if wall and wall["loop"]:
        out.append(f'<path class="map-wall{fine}" d="{_poly(pts(wall["loop"]))}"/>')
        for v in wall["towers"]:
            x, y = vertices[v]
            out.append(f'<circle class="map-tower" cx="{_n(x)}" cy="{_n(-y)}" r="{tower}"/>')
        for v in wall["gates"]:
            x, y = vertices[v]
            out.append(f'<circle class="map-gate{fine}" cx="{_n(x)}" cy="{_n(-y)}" r="{gate}"><title>'
                       f'{escape(_("Gate"))}</title></circle>')
        if harbour.get("gate") is not None:
            x, y = vertices[harbour["gate"]]
            out.append(f'<circle class="map-gate{fine}" cx="{_n(x)}" cy="{_n(-y)}" r="{gate}"><title>'
                       f'{escape(_("Harbour gate"))}</title></circle>')

    # Labels and landmarks.
    for number, (x, y, size) in sorted(data["labels"].items(), key=lambda item: int(item[0])):
        district = districts.get(int(number))
        if not district:
            continue
        icon = district.district_type.symbol
        if icon in SYMBOLS:
            out.append(f'<use href="#icon-{icon}" class="map-icon" x="{_n(x - size / 2)}" '
                       f'y="{_n(-y + size * 0.45)}" width="{_n(size)}" height="{_n(size)}"/>')
        out.append(f'<text class="map-label" data-d="{district.number}" x="{_n(x)}" y="{_n(-y)}" '
                   f'font-size="{_n(size)}">{escape(district.name)}</text>')
    out.append("</g></svg>")
    return "".join(out)


# --- the click information ------------------------------------------------------------------

def default_tier(index, wealth):
    """A building's tier without people: by its district's wealth, varied."""
    return max(0, min(4, round(wealth / 25 + ((index * 7919) % 5 - 2) * 0.45)))


def lot_kind(home, has_homes):
    if not has_homes:
        return "home"
    if not home or (not home["b"] and not home["h"]):
        return "empty"
    if home["b"]:
        return "shop"
    return "tenement" if len(home["h"]) > 1 else "home"


def _houses(data, number, colour, homes, titles, seed, wealth):
    """The plots of one district: their grounds (yards, kitchen gardens,
    gardens), the houses on them and the trees in the gardens; the courts
    behind the plots."""
    out = []
    courts = {True: [], False: []}
    for court in data.get("courts") or ():
        if court["d"] == number:
            courts[court["g"]].append(_poly(court["p"]))
    for garden, paths in courts.items():
        if paths:
            out.append(f'<path d="{"".join(paths)}" fill="{COURTS[garden]}"/>')
    grounds = {"yard": [], "kitchen": [], "garden": []}
    houses, trees = [], []
    has_homes = bool(homes)
    for i, lot in enumerate(data["lots"]):
        if lot["d"] != number:
            continue
        home = homes.get(i) if has_homes else None
        q = lot["q"]
        if lot.get("seat"):
            # A seat of the leading figures: one large building on its block.
            title = titles.get(i) or SEAT_NAMES.get(lot["seat"], "")
            houses.append(f'<path class="map-building is-seat" data-i="{i}" '
                          f'd="{_poly(list(zip(q[0::2], q[1::2])))}" fill="{_shade(colour, 0.6)}">'
                          f"<title>{escape(str(title))}</title></path>")
            continue
        kind = lot_kind(home, has_homes)
        tier = home["t"] if home else default_tier(i, wealth)
        shape = house_shape(lot, tier, kind, i, seed)
        grounds[shape["ground"]].append(_poly(list(zip(q[0::2], q[1::2]))))
        title = titles.get(i)
        css = {"home": "is-home", "tenement": "is-home is-tenement", "shop": "is-shop", "empty": "is-empty"}[kind]
        houses.append(f'<path class="map-building {css if has_homes else ""}" data-i="{i}" '
                      f'd="{_poly(shape["outline"])}" fill="{_shade(colour, SHADES[kind])}">'
                      + (f"<title>{escape(title)}</title>" if title else "") + "</path>")
        if shape["tree"]:
            trees.append(shape["tree"])
    for ground, paths in grounds.items():
        if paths:
            out.append(f'<path d="{"".join(paths)}" fill="{GROUNDS[ground]}"/>')
    out += houses
    out += [_tree(x, y, r) for x, y, r in trees]
    return out


# Businesses darker, tenements a little darker than the district's colour:
# as fills, so hovering (which brightens) never hides them.
SHADES = {"home": 1.0, "tenement": 0.9, "shop": 0.72, "empty": 1.0}


def _shade(colour, factor):
    if factor == 1.0 or not colour.startswith("#") or len(colour) != 7:
        return colour
    rgb = [max(0, min(255, round(int(colour[k:k + 2], 16) * factor))) for k in (1, 3, 5)]
    return "#" + "".join(f"{v:02x}" for v in rgb)


def _tree(x, y, r):
    return f'<circle class="map-tree" cx="{_n2(x)}" cy="{_n2(-y)}" r="{_n2(r)}"/>'


def _n2(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _well(x, y):
    return f'<circle class="map-well" cx="{_n2(x)}" cy="{_n2(-y)}" r="0.09"><title>{escape(_("Public well"))}</title></circle>'


def _stall(x, y, angle, k):
    return (f'<rect class="map-stall" x="-0.1" y="-0.065" width="0.2" height="0.13" '
            f'fill="{STALL_COLOURS[k % len(STALL_COLOURS)]}" '
            f'transform="translate({_n2(x)},{_n2(-y)}) rotate({_n(-angle)})"/>')


def _open_spaces(data, places=None):
    """Squares, markets, greens, parks, gardens and the main market, each
    clickable (data-s: its index in places), with their wells, stalls,
    landmarks and trees; the trees of the courts."""
    names = {"square": _("Square"), "market": _("Market square"), "green": _("Green"), "park": _("Park"),
             "garden": _("Gardens and orchards"), "main": _("Market square")}
    places = places or []
    out, marks = [], []
    rows = [(space["k"], space["p"], space["well"], space["stalls"]) for space in data.get("spaces") or ()]
    market = data.get("market")
    if market and data.get("lots"):
        rows.append(("main", market["p"], market["well"], market["stalls"]))
    for index, (kind, poly, well, stalls) in enumerate(rows):
        place = places[index] if index < len(places) else None
        title = place["name"] if place else names[kind]
        out.append(f'<path class="map-space" data-s="{index}" d="{_poly(poly)}" '
                   f'fill="{SPACE_FILLS.get(kind, PAVED)}"><title>{escape(title)}</title></path>')
        stood = (place or {}).get("landmarks", ())
        out += [_stall(x, y, a, k) for k, (x, y, a) in enumerate(stalls)
                if not any(covers(landmark, x, y, STALL) for landmark in stood)]
        if well:
            out.append(_well(*well))
        for landmark in stood:
            marks.append(_landmark(landmark, index))
    spots = [lm for place in places[:len(rows)]  # not the harbour, drawn by _harbour
             for lm in place.get("landmarks", ())]
    trees = [t for t in data.get("trees") or () if not any(covers(landmark, *t) for landmark in spots)]
    out += [_tree(x, y, r) for x, y, r in trees]
    out += marks
    return out


def _light(r):
    """A lighthouse seen from above: its footing, gallery and lamp."""
    return (f'<circle class="map-light-base" r="{r}"/><circle class="map-light-tower" r="{round(r * 0.66, 2)}"/>'
            f'<circle class="map-light-lamp" r="{round(r * 0.32, 2)}"/>')


# A crane: its house with the treadwheel, and the arm over the water.
STRUCTURES = {"beacon": _light(0.6), "lighthouse": _light(1.0), "great-lighthouse": _light(1.5),
              "crane": '<path class="map-crane-arm" d="M0 0L.9 -.5"/><rect class="map-crane" x="-.35" y="-.3" width=".7" height=".6"/>'}


def harbour_structures():
    return {"beacon": _("Harbour light"), "lighthouse": _("Lighthouse"),
            "great-lighthouse": _("Great lighthouse"), "crane": _("Treadwheel crane")}


def harbour_index(data):
    """The harbour's number among the map's places: after the open places
    and the main market (open_places)."""
    return len(data.get("spaces") or ()) + bool(data.get("market") and data.get("lots"))


def _harbour(data, places=None):
    """The harbour: its basin (what a click selects), quay, piers and
    breakwater; its symbol where the city is drawn in blocks."""
    harbour = data.get("harbour")
    if not harbour:
        return []
    index = harbour_index(data)
    title = places[index]["name"] if places and index < len(places) else _("Harbour")
    out = [f'<g class="map-harbour" data-s="{index}"><title>{escape(title)}</title>',
           f'<path class="map-space map-basin" data-s="{index}" d="{_poly(harbour["area"])}" fill="{WATER}"/>',
           f'<path class="map-quay" d="{_poly(harbour["quay"])}" fill="{QUAY}"/>']
    if harbour["piers"]:
        out.append(f'<path class="map-pier" d="{"".join(_line(pier) for pier in harbour["piers"])}"/>')
    if harbour["breakwater"]:
        out.append(f'<path class="map-breakwater" d="{"".join(_line(arm) for arm in harbour["breakwater"])}"/>')
    names = harbour_structures()
    for row in harbour.get("structures") or ():
        turn = f' rotate({_n(-row["a"])})' if row.get("a") else ""
        out.append(f'<g transform="translate({_n2(row["x"])},{_n2(-row["y"])}){turn}"><title>{escape(names[row["k"]])}</title>'
                   f'{STRUCTURES[row["k"]]}</g>')
    if not data.get("lots"):
        (x, y), size = harbour["middle"], 0.4 * SPACING
        out.append(f'<use href="#icon-anchor" class="map-icon" x="{_n(x - size / 2)}" y="{_n(-y - size * 0.3)}" '
                   f'width="{_n(size)}" height="{_n(size)}"/>')
    out.append("</g>")
    return out


HARBOUR_KINDS = {harbours.SEA: _lazy("Sea harbour"), harbours.RIVER: _lazy("River harbour"),
                 harbours.LAKE: _lazy("Lake harbour")}
CUSTOMS = ("customs-officer", "customs-master", "customs-commissioner")
OFFICIALS_SHOWN = 12


def harbour_businesses(settlement, data):
    """The businesses by the harbour's entrance (engine/harbour.py row),
    nearest first; none before the people are generated."""
    harbour = data.get("harbour")
    if not harbour:
        return []
    ids = harbours.row(list(settlement.businesses.filter(
        business_type__slug__in=harbours.ROW, district__number=harbour["d"]).annotate(
        on=Count("street")).values_list("pk", "business_type__slug", "district__number", "on")), harbour["d"])
    found = Business.objects.select_related("business_type").in_bulk(ids)
    return [found[pk] for pk in ids]


def harbour_place(settlement, data):
    """The harbour as a place of the map, None without one: {"name", "kind",
    "text", "landmarks", "facts": [[label, value]], "trades": [{"name",
    "count", "url"}], "quayside": [{"name", "count", "url"}] (the
    businesses by its entrance), "officials": [{"role", "name", "url"}], "more"}."""
    from rules.models import Role

    harbour = data.get("harbour")
    if not harbour:
        return None
    name, text = harbours.describe(settlement.seed, harbour,
                                   set(settlement.districts.values_list("name", flat=True)))
    counts = sea_trades(settlement)
    listed = reverse("world:business_list", args=[settlement.pk]) if settlement.people.exists() else ""
    trades = [{"name": type_name, "count": counts[slug], "url": f"{listed}?type={slug}" if listed else ""}
              for slug, type_name in BusinessType.objects.filter(slug__in=counts).order_by("name")
              .values_list("slug", "name")]
    trades.sort(key=lambda row: -row["count"])
    # Who runs it: the offices only a harbour has, those of the harbour
    # office, and customs.
    roles = [role.pk for role in Role.objects.all()
             if role.slug in CUSTOMS or "harbour-offices" in (role.businesses or ())
             or any(rule.get("requires_tag") == "harbour" for rule in role.rules or ())]
    offices = list(Office.objects.filter(settlement=settlement, role__in=roles).select_related("role", "holder", "guild")
                   .order_by("role__importance", "role__name", "seat"))
    # The harbour's own first, the customs officers after them.
    offices.sort(key=lambda office: office.role.slug in CUSTOMS)
    officials = [{"role": office.title, "name": office.holder.full_name if office.holder else _("vacant"),
                  "url": reverse("world:person_detail", args=[settlement.pk, office.holder.number])
                  if office.holder else ""} for office in offices[:OFFICIALS_SHOWN]]
    names = harbour_structures()
    built = Counter(names[row["k"]] for row in harbour.get("structures") or ())
    return {"name": name, "kind": str(HARBOUR_KINDS[harbour["kind"]]), "text": text,
            "landmarks": [{"name": f"{what} ({n})" if n > 1 else what} for what, n in built.items()],
            "facts": [[_("Piers"), harbour["n"]], [_("Breakwater"), _("yes") if harbour["breakwater"] else _("no")]],
            "quayside": [{"name": str(business),
                          # The kind, unless the name says it already.
                          "count": "" if business.business_type.name in str(business)
                          else business.business_type.name,
                          "url": reverse("world:business_detail", args=[settlement.pk, business.pk])}
                         for business in harbour_businesses(settlement, data)],
            "trades": trades, "officials": officials, "more": max(0, len(offices) - OFFICIALS_SHOWN)}


LANDMARK_INK = "#4a3b2c"


def _landmark(landmark, index):
    """A landmark's symbol, about 3 to 15 m across, clickable like its place;
    its size as in engine/landmarks.py SYMBOLS, which keeps it inside."""
    x, y = landmark["x"], -landmark["y"]
    kind = landmark["symbol"]
    shapes = {
        "fountain": f'<circle r="0.17" fill="{WATER}" stroke="{LANDMARK_INK}"/><circle r="0.05" fill="#fff"/>',
        "statue": f'<rect x="-0.08" y="-0.08" width="0.16" height="0.16" fill="#cbbfa8" stroke="{LANDMARK_INK}"/>'
                  f'<circle r="0.04" fill="{LANDMARK_INK}"/>',
        "cross": f'<path d="M0-.16V.16M-.11-.06H.11" stroke="{LANDMARK_INK}" stroke-width="0.05" fill="none"/>',
        "shrine": f'<path d="M-.1.08V-.04L0-.13.1-.04V.08Z" fill="#e3d3ad" stroke="{LANDMARK_INK}"/>',
        "gallows": f'<path d="M-.08.12V-.12H.08V-.04" stroke="{LANDMARK_INK}" stroke-width="0.04" fill="none"/>',
        "post": f'<circle r="0.05" fill="{LANDMARK_INK}"/>',
        "stone": '<ellipse rx="0.09" ry="0.13" fill="#a59d8f" stroke="#5e574b"/>',
        "pond": f'<ellipse rx="0.3" ry="0.2" fill="{WATER}" stroke="#6f93a8"/>',
        "hall": f'<rect x="-0.22" y="-0.14" width="0.44" height="0.28" fill="#cdb991" stroke="{LANDMARK_INK}"/>'
                f'<path d="M-.22 0H.22" stroke="{LANDMARK_INK}" fill="none"/>',
        "stalls": "".join(f'<rect x="{dx}" y="-0.06" width="0.12" height="0.12" fill="{STALL_COLOURS[k]}" '
                          f'stroke="{LANDMARK_INK}"/>' for k, dx in enumerate((-0.22, -0.06, 0.1))),
        "pens": f'<rect x="-0.2" y="-0.14" width="0.4" height="0.28" fill="none" stroke="{LANDMARK_INK}" '
                f'stroke-dasharray="0.04 0.03"/>',
        "tree": '<circle r="0.26" fill="#6d8c48" stroke="#4d6632"/>',
        "maze": f'<rect x="-0.2" y="-0.2" width="0.4" height="0.4" fill="#9cb873" stroke="#4d6632"/>'
                f'<rect x="-0.12" y="-0.12" width="0.24" height="0.24" fill="none" stroke="#4d6632"/>',
        "beds": "".join(f'<rect x="-0.2" y="{dy}" width="0.4" height="0.06" fill="#8f7a4e"/>'
                        for dy in (-0.15, -0.03, 0.09)),
    }
    return (f'<g class="map-landmark" data-s="{index}" transform="translate({_n2(x)},{_n2(y)}) scale({landmark["scale"]})">'
            f'<title>{escape(landmark["name"])}</title>{shapes.get(kind, shapes["post"])}</g>')


def place_kinds():
    """The names of the open places' kinds."""
    return {"square": _("Square"), "market": _("Market square"), "green": _("Green"), "park": _("Park"),
            "garden": _("Gardens and orchards"), "main": _("Main market square")}


def open_places(settlement, data, districts):
    """Names, landmarks and descriptions of the map's open places
    (engine/landmarks.py), from the town's facts: its size, tags,
    resources, the races and gods of its people (or its chosen races),
    their family names; each place's district type, wealth and race."""
    from .previews import settlement_resources

    rows = [(space["k"], space["p"], space["well"], space["d"], space["stalls"]) for space in data.get("spaces") or ()]
    market = data.get("market")
    if market and data.get("lots"):
        plaza = next((cell["d"] for cell in data["cells"] if cell["k"] == "plaza"), None)
        rows.append(("main", market["p"], market["well"], plaza, market["stalls"]))
    if not rows:
        return []
    people = Person.records.filter(settlement=settlement, presence=Presence.RESIDENT)
    races = list(people.order_by().values_list("race__slug", flat=True).distinct())
    if not races:
        races = list(settlement.dominant_races.values_list("slug", flat=True))
    deities = dict(people.exclude(deity=None).order_by().values_list("deity__name")
                   .annotate(n=Count("id")).order_by("-n")[:8])
    if not deities:
        deities = {name: 1 for name in Business.objects.filter(settlement=settlement).exclude(deity=None)
                   .values_list("deity__name", flat=True).distinct()}
    families = [name for name, _n in people.exclude(family_name="").order_by().values_list("family_name")
                .annotate(n=Count("id")).order_by("-n", "family_name")[:60]]
    town = {"population": settlement.population, "tags": settlement.tag_set,
            "resources": settlement_resources(settlement), "races": races, "deities": deities,
            "families": families}
    places = []
    for kind, poly, well, number, stalls in rows:
        district = districts.get(number)
        places.append({"kind": kind, "poly": [tuple(p) for p in poly], "well": well, "stalls": stalls,
                       "district_type": district.district_type.slug if district else None,
                       "wealth": district.wealth if district else 50,
                       "race": district.race.slug if district and district.race_id else None,
                       "race_name": district.race.name if district and district.race_id else None})
    return plan_places(settlement.seed, places, town)


def building_titles(settlement, homes):
    """Hover texts of the buildings: the business, or the family names of
    the household(s). {lot index: text}."""
    # The peoples' buildings are on the map before the people are.
    peoples = people_buildings(settlement)
    titles = {i: peoples[lot["seat"]][0]["name"] for i, lot in enumerate((settlement.map_data or {}).get("lots") or ())
              if lot.get("seat") in peoples}
    if not homes:
        return titles
    names = dict(settlement.businesses.values_list("pk", "name"))
    types = dict(settlement.businesses.values_list("pk", "business_type__name"))
    family = {}
    for household, given, surname in (Person.records.filter(settlement=settlement, presence=Presence.RESIDENT)
                                      .exclude(household=None).order_by("index")
                                      .values_list("household", "given_name", "family_name")):
        family.setdefault(household, surname or given)
    for i, home in homes.items():
        if home["b"]:
            titles[i] = names.get(home["b"]) or types.get(home["b"], "")
        elif home["h"]:
            families = [family.get(h, "?") for h in home["h"]]
            titles[i] = (_("Household %(names)s") % {"names": families[0]} if len(families) == 1 else
                         _("Tenement: %(count)s households") % {"count": len(families)})
    return titles


def _district_link(settlement, district):
    return {"name": district.name, "url": reverse("world:district_detail", args=[settlement.pk, district.number])}


def business_info(settlement, business):
    """What a click on a business shows, in the form of building_info but
    without a building: all there is where a city is drawn in blocks. A
    bookmark on it is one on the business, which has a page."""
    return {
        "description": (stage_of(business) or {}).get("description", ""), "households": [], "has_homes": False, "seat": None,
        "district": _district_link(settlement, business.district) if business.district else None,
        "mark": {"kind": MarkKind.BUSINESS.value, "key": business_mark_key(business)},
        "business": {
            "name": str(business), "url": reverse("world:business_detail", args=[settlement.pk, business.pk]),
            "type": business.business_type.name, "street": business.street.name if business.street else "",
            "owner": business.owner.full_name if business.owner else "",
            "staff": business.staff.count(),
        },
    }


def building_info(settlement, home, lot, index=0, has_homes=True):
    """What a click on a building shows: a description, its district, its
    business (with owner and staff) and who lives there, household by
    household."""
    info = {"description": "", "district": None, "business": None, "households": [], "has_homes": has_homes,
            "seat": None, "mark": {"kind": MarkKind.BUILDING.value, "key": str(index)}}
    if lot.get("seat") in SEAT_NAMES:
        info["seat"] = {"n": seat_numbers(settlement.map_data or {}).get(index),
                        "name": str(SEAT_NAMES.get(lot["seat"], lot["seat"]))}
    district = (settlement.districts.select_related("district_type").filter(number=lot["d"]).first()
                if lot["d"] is not None else None)
    if district:
        info["district"] = _district_link(settlement, district)
    business = None
    if home and home.get("b"):
        business = (Business.objects.filter(pk=home["b"], settlement=settlement)
                    .select_related("business_type", "owner", "street").first())
        if business:
            info.update({key: value for key, value in business_info(settlement, business).items()
                         if key in ("business", "mark")})
    if home and home.get("h"):
        people = (Person.records.filter(settlement=settlement, household__in=home["h"])
                  .select_related("race", "character_class", "profession").order_by("household", "index"))
        groups = {}
        for person in people:
            groups.setdefault(person.household, []).append({
                "name": person.full_name or f"#{person.number}",
                "url": reverse("world:person_detail", args=[settlement.pk, person.number]),
                "age": person.age, "race": person.race.name,
                "job": (person.profession.name if person.profession else
                        _("child") if person.presence == Presence.CHILD else ""),
            })
        info["households"] = [groups[h] for h in home["h"] if h in groups]
    stage = stage_of(business) if business else None
    if stage or lot.get("seat") and lot["seat"] not in SEAT_NAMES:
        # A people's building: its own words.
        found = stage or people_buildings(settlement).get(lot["seat"], (None,))[0]
        if found:
            info["description"] = found["description"]
            return info
    info["description"] = describe(settlement.seed, index, building_facts(settlement, home, lot, index, district,
                                                                          has_homes))
    return info


def building_facts(settlement, home, lot, index, district, has_homes=True):
    """The facts engine/house_descriptions.py describes a building from."""
    from .previews import settlement_resources

    from engine.townplots import SEAT_YARDS

    wealth = district.wealth if district else 50
    kind = lot_kind(home, has_homes)
    tier = home["t"] if home else default_tier(index, wealth)
    if lot.get("seat"):
        # A seat: the whole building on its block, a yard or a garden round it.
        kind, tier = "seat", 4
        shape = {"ground": "yard" if lot["seat"] in SEAT_YARDS else "garden", "width": lot["w"], "depth": lot["dp"]}
    else:
        shape = house_shape(lot, tier, kind, index, settlement.seed)
    facts = {
        "kind": kind, "tier": tier, "ground": shape["ground"], "corner": bool(lot.get("c")),
        "seat": lot.get("seat"), "width": shape["width"] * METRES, "depth": shape["depth"] * METRES,
        "district_type": district.district_type.slug if district else None, "district_wealth": wealth,
        "population": settlement.population, "tags": settlement.tag_set,
        "resources": settlement_resources(settlement), "business": None, "households": [],
    }
    if home and home.get("b"):
        business = Business.objects.filter(pk=home["b"], settlement=settlement).select_related(
            "business_type").first()
        if business:
            facts["business"] = {"name": business.name,
                                 "group": business.business_type.trade_group}
    if home and home.get("h"):
        rows = {}
        for person in (Person.records.filter(settlement=settlement, household__in=home["h"])
                       .select_related("race", "deity").order_by("household", "index")):
            row = rows.setdefault(person.household, {"family": "", "size": 0, "children": 0, "races": [],
                                                     "deity": None})
            row["size"] += 1
            row["family"] = row["family"] or person.family_name
            if person.presence == Presence.CHILD:
                row["children"] += 1
            else:
                row["races"].append(person.race.slug)
                row["deity"] = row["deity"] or (person.deity.name if person.deity_id else None)
        facts["households"] = [rows[h] for h in home["h"] if h in rows]
    return facts


def district_info(settlement, districts):
    """{number: {...}} for the click panel: name, type, wealth, adults,
    where, residents by race (with people), streets and the main trades."""
    has_people = settlement.people.exists()
    races = {}
    if has_people:
        for number, name, n in (Person.records.filter(settlement=settlement, presence=Presence.RESIDENT)
                                .exclude(district=None).order_by()
                                .values_list("district__number", "race__name").annotate(n=Count("id"))):
            races.setdefault(number, []).append((name, n))
    trade_names = dict(BusinessType.objects.values_list("slug", "name"))
    streets = {}
    for street in Street.objects.filter(district__settlement=settlement).select_related(
            "business_type", "district").order_by("-count", "name"):
        streets.setdefault(street.district.number, []).append(
            [street.name, street.business_type.name, street.count])
    people_url = reverse("world:person_list", args=[settlement.pk])
    info = {}
    for number, district in districts.items():
        mix = sorted(races.get(number, []), key=lambda row: (-row[1], row[0]))
        total = sum(n for _name, n in mix) or 1
        trades = Counter(district.businesses or {}).most_common(6)
        info[number] = {
            "name": district.name,
            "type": district.district_type.name,
            "colour": type_colour(district.district_type.slug),
            "race": district.race.name if district.race else "",
            "wealth": f"{district.wealth_label} ({district.wealth})",
            "adults": district.adults,
            "where": district.ring_name + (f", {district.direction}" if district.direction else ""),
            "url": reverse("world:district_detail", args=[settlement.pk, number]),
            "people": f"{people_url}?district={number}#inhabitants" if has_people else "",
            "races": [[name, n, round(100 * n / total)] for name, n in mix[:6]],
            "streets": streets.get(number, [])[:8],
            "more_streets": max(0, len(streets.get(number, [])) - 8),
            "trades": [[trade_names.get(slug, slug), n] for slug, n in trades],
            "businesses": district.business_total,
        }
    return info


# The seats' buildings by type, in the singular (business type names are plural).
SEAT_NAMES = {
    "town-halls-and-chanceries": _lazy("Town hall"), "courts-of-law": _lazy("Court of law"),
    "garrisons": _lazy("Garrison and barracks"), "temples": _lazy("Temple"),
    "great-temples": _lazy("Great temple"), "watch-houses": _lazy("Watch house"),
    "militia-halls": _lazy("Militia hall"), "trading-houses": _lazy("Trading house"),
}


def seat_numbers(data):
    """{lot index: number} of the seats' buildings, numbered by district
    and type."""
    seats = sorted((lot["d"] if lot["d"] is not None else 0, lot["seat"], i)
                   for i, lot in enumerate(data.get("lots") or ()) if lot.get("seat") in SEAT_NAMES)
    return {i: n for n, (_d, _slug, i) in enumerate(seats, start=1)}


def seat_rows(settlement, data, homes):
    """The seats for the legend, one row per type: [{"kind", "seats": [{"n",
    "i", "name"}]}], in order of their first number."""
    numbers = seat_numbers(data)
    if not numbers:
        return []
    business_ids = {i: home["b"] for i, home in (homes or {}).items() if home.get("b")}
    names = dict(Business.objects.filter(pk__in=business_ids.values()).values_list("pk", "name"))
    rows = {}
    for i, n in sorted(numbers.items(), key=lambda item: item[1]):
        slug = data["lots"][i]["seat"]
        kind = str(SEAT_NAMES.get(slug, slug))
        row = rows.setdefault(slug, {"kind": kind, "seats": []})
        row["seats"].append({"n": n, "i": i, "name": names.get(business_ids.get(i)) or kind})
    return list(rows.values())


def legend(districts):
    """The district types on the map with their colours, by first appearance."""
    seen = {}
    for district in sorted(districts.values(), key=lambda d: d.number):
        slug = district.district_type.slug
        if slug not in seen:
            seen[slug] = {"name": district.district_type.name, "colour": type_colour(slug),
                          "icon": district.district_type.symbol, "count": 0}
        seen[slug]["count"] += 1
    return list(seen.values())


def street_lookup(settlement):
    return {(number, slug): (name, trade, count) for number, slug, name, trade, count in
            Street.objects.filter(district__settlement=settlement).values_list(
                "district__number", "business_type__slug", "name", "business_type__name", "count")}


def district_rows(settlement):
    return {d.number: d for d in settlement.districts.select_related("district_type", "race")}


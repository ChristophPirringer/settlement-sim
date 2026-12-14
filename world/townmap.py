"""The town map of a settlement: geometry from engine/townmap.py, stored on
the settlement, drawn as SVG with a legend and click information.

The geometry follows the districts (and through them the settlement's
inputs): it is made again whenever the districts are, and kept otherwise,
so hand edits (renamed districts and streets, moved households) change the
labels and the click information, never the drawing.
"""
import hashlib
import json
from collections import Counter

from django.db.models import Count
from django.urls import reverse
from django.utils.html import escape
from django.utils.translation import gettext as _

from engine.townmap import MAP_VERSION, SPACING, build_map
from rules.models import BusinessType

from .districts import ensure_districts
from .models import Person, Presence, Settlement, Street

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
# Symbols for district types with a landmark (drawn at the label).
ICONS = {"castle": "castle", "temple": "temple", "garrison": "garrison", "university": "university",
         "docks": "anchor", "market": "market"}
INSET = 0.07 * SPACING  # half the width of the streets between cells
ALLEY = 0.03 * SPACING  # half the width of the alleys between blocks


def type_colour(slug):
    if slug in TYPE_COLOURS:
        return TYPE_COLOURS[slug]
    hue = int(hashlib.sha256(slug.encode()).hexdigest()[:4], 16) % 360
    return f"hsl({hue}, 35%, 72%)"


def map_fingerprint(settlement):
    return hashlib.sha256(json.dumps([settlement.districts_fingerprint, MAP_VERSION]).encode()).hexdigest()


def ensure_map(settlement):
    """The settlement's map geometry, made (and stored) when missing or when
    the districts it was drawn for have changed."""
    ensure_districts(settlement)
    fingerprint = map_fingerprint(settlement)
    if settlement.map_fingerprint == fingerprint and settlement.map_data:
        return settlement.map_data
    districts = [{"number": d.number, "ring": d.ring, "angle": d.angle, "adults": d.adults, "wealth": d.wealth}
                 for d in settlement.districts.all()]
    streets = list(Street.objects.filter(district__settlement=settlement)
                   .values_list("district__number", "business_type__slug"))
    data = build_map(settlement.seed, districts, settlement.layout or {}, streets, settlement.population)
    # update() instead of save(), so "last changed" does not move.
    Settlement.objects.filter(pk=settlement.pk).update(map_data=data, map_fingerprint=fingerprint)
    settlement.map_data, settlement.map_fingerprint = data, fingerprint
    return data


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


def render_svg(data, districts, street_names):
    """The map as an SVG text. districts: {number: District} (with
    district_type); street_names: {(district number, trade slug): (name,
    trade name, count)}."""
    vertices = data["vertices"]
    radius = data["radius"]

    def pts(ids):
        return [vertices[i] for i in ids]

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" class="town-map" id="town-map" '
           f'viewBox="{_n(-radius)} {_n(-radius)} {_n(2 * radius)} {_n(2 * radius)}" '
           f'data-radius="{_n(radius)}" data-town="{_n(data["town_radius"])}" role="img" aria-label="{escape(_("Town map"))}">']
    out.append(_ICON_DEFS)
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
        blocks = "".join(
            "".join(_poly(_inset(block, ALLEY)) for block in c["b"]) if "b" in c else _poly(_inset(pts(c["v"]), INSET))
            for c in cells if c["k"] == "town")
        plaza = "".join(_poly(_inset(pts(c["v"]), INSET)) for c in cells if c["k"] == "plaza")
        if district:
            title = f"{district.name} ({district.district_type.name})"
            out.append(f'<g class="map-district" data-d="{number}" tabindex="0"><title>{escape(title)}</title>')
        else:
            out.append('<g class="map-district">')
        if blocks:
            out.append(f'<path d="{blocks}" fill="{colour}"/>')
        if plaza:
            out.append(f'<path class="map-plaza" d="{plaza}" fill="{STREET}" stroke="{colour}" '
                       f'stroke-width="0.5"/>')
        out.append("</g>")

    if data.get("river"):
        out.append(f'<path class="map-river" d="{_line(data["river"]["points"])}" fill="none" stroke="{WATER}" '
                   f'stroke-width="{_n(data["river"]["width"])}" stroke-linecap="round" stroke-linejoin="round"/>')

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
    if data["country_roads"]:
        out.append('<path class="map-road map-country-road" d="'
                   + "".join(_line(pts(p)) for p in data["country_roads"]) + '"/>')
    if data["roads"]:
        out.append('<path class="map-road" d="' + "".join(_line(pts(p)) for p in data["roads"]) + '"/>')
    for x, y, angle in data["bridges"]:
        width = (data["river"] or {}).get("width", SPACING / 2) * 1.8
        out.append(f'<rect class="map-bridge" x="{_n(-width / 2)}" y="-0.7" width="{_n(width)}" height="1.4" '
                   f'transform="translate({_pt(x, y)}) rotate({_n(-angle)})"/>')

    # Walls, towers, gates.
    wall = data.get("wall")
    if wall and wall["loop"]:
        out.append(f'<path class="map-wall" d="{_poly(pts(wall["loop"]))}"/>')
        for v in wall["towers"]:
            x, y = vertices[v]
            out.append(f'<circle class="map-tower" cx="{_n(x)}" cy="{_n(-y)}" r="0.7"/>')
        for v in wall["gates"]:
            x, y = vertices[v]
            out.append(f'<circle class="map-gate" cx="{_n(x)}" cy="{_n(-y)}" r="0.9"><title>'
                       f'{escape(_("Gate"))}</title></circle>')

    # Labels and landmarks.
    for number, (x, y, size) in sorted(data["labels"].items(), key=lambda item: int(item[0])):
        district = districts.get(int(number))
        if not district:
            continue
        icon = ICONS.get(district.district_type.slug)
        if icon:
            out.append(f'<use href="#icon-{icon}" class="map-icon" x="{_n(x - size / 2)}" '
                       f'y="{_n(-y + size * 0.45)}" width="{_n(size)}" height="{_n(size)}"/>')
        out.append(f'<text class="map-label" data-d="{district.number}" x="{_n(x)}" y="{_n(-y)}" '
                   f'font-size="{_n(size)}">{escape(district.name)}</text>')
    out.append("</g></svg>")
    return "".join(out)


# Simple landmark symbols on a 10 x 10 grid.
_ICON_DEFS = (
    '<defs>'
    '<symbol id="icon-castle" viewBox="0 0 10 10"><path d="M1 9V3h1.5v1.5H4V3h2v1.5h1.5V3H9v6Z" '
    'fill="#4a3b2c"/></symbol>'
    '<symbol id="icon-temple" viewBox="0 0 10 10"><path d="M5 1 9 4H1Zm-3 4h1.2v3.5H2Zm2.4 0h1.2v3.5H4.4Zm2.4 '
    '0H8v3.5H6.8ZM1 9h8v.8H1Z" fill="#4a3b2c"/></symbol>'
    '<symbol id="icon-garrison" viewBox="0 0 10 10"><path d="M5 1 9 2.5V5c0 2.4-1.7 3.7-4 4.5C2.7 8.7 1 7.4 1 '
    '5V2.5Z" fill="#4a3b2c"/></symbol>'
    '<symbol id="icon-university" viewBox="0 0 10 10"><path d="M1 2.5h3.6c.2 0 .4.2.4.4V9c-.4-.5-1-.7-1.6-.7H1Zm8 '
    '0H5.4c-.2 0-.4.2-.4.4V9c.4-.5 1-.7 1.6-.7H9Z" fill="#4a3b2c"/></symbol>'
    '<symbol id="icon-anchor" viewBox="0 0 10 10"><path d="M4.4 1.5a.6.6 0 1 1 1.2 0V3H7v1H5.6v4.1C7 7.9 8 7 '
    '8.2 5.8H7.4L8.7 4.4 10 5.8h-.8C9 7.8 7.2 9.2 5 9.2S1 7.8.8 5.8H0l1.3-1.4 1.3 1.4h-.8C2 7 3 7.9 4.4 8.1V4H3V3h1.4Z" '
    'fill="#4a3b2c"/></symbol>'
    '<symbol id="icon-market" viewBox="0 0 10 10"><path d="M1 3.5 2 1h6l1 2.5Zm0 .8h8V5H1Zm1 1.4h1.2V9H2Zm4.8 '
    '0H8V9H6.8ZM1 9h8v.8H1Z" fill="#4a3b2c"/></symbol>'
    '</defs>'
)


# --- the click information ------------------------------------------------------------------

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


def legend(districts):
    """The district types on the map with their colours, by first appearance."""
    seen = {}
    for district in sorted(districts.values(), key=lambda d: d.number):
        slug = district.district_type.slug
        if slug not in seen:
            seen[slug] = {"name": district.district_type.name, "colour": type_colour(slug),
                          "icon": ICONS.get(slug, ""), "count": 0}
        seen[slug]["count"] += 1
    return list(seen.values())


def street_lookup(settlement):
    return {(number, slug): (name, trade, count) for number, slug, name, trade, count in
            Street.objects.filter(district__settlement=settlement).values_list(
                "district__number", "business_type__slug", "name", "business_type__name", "count")}


def district_rows(settlement):
    return {d.number: d for d in settlement.districts.select_related("district_type", "race")}


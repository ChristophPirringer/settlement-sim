"""The symbols of the businesses on the town map, and the owner's markers.

The symbols belong to the business types (rules/map_symbols.py, chosen in
the rules editor). The page gets every business with a symbol as one short
row and static/js/town_map.js draws those of the part of the map in view: a
city has thousands. The legend has one line per symbol with a count, so it
never gets longer than the list of symbols.
"""
from collections import Counter

from engine.rng import make_rng
from rules.map_symbols import SYMBOLS, symbol_label

from .models import Business


def business_symbols(settlement, data, homes):
    """{"kinds": [{"key", "label", "count", "detail"}], "points": [[x, y,
    index of the kind, lot index or business id, 1 on a numbered seat]],
    "lots": whether the points are lots}. Empty before the people are made.

    With buildings drawn a symbol stands on its business's building. A city
    drawn in blocks has none: there each business gets a spot in its
    district, along its trade's street if it lies on one."""
    rows = list(Business.objects.filter(settlement=settlement, business_type__symbol__in=SYMBOLS).order_by(
        "business_type__slug", "number").values_list(
        "pk", "business_type__symbol", "business_type__name", "district__number",
        "street__district__number", "street__business_type__slug"))
    lots = data.get("lots") or []
    spots = _lot_spots(lots, homes) if lots else _block_spots(settlement, data, rows)
    placed = [(row, spots[row[0]]) for row in rows if row[0] in spots]
    names = {}
    for (_pk, symbol, name, *_rest), _spot in placed:
        names.setdefault(symbol, Counter())[name] += 1
    kinds = sorted(names, key=lambda key: symbol_label(key).casefold())
    place = {key: k for k, key in enumerate(kinds)}
    return {
        "kinds": [{"key": key, "label": symbol_label(key), "count": sum(names[key].values()),
                   "detail": ", ".join(f"{name}: {n}" for name, n in names[key].most_common())} for key in kinds],
        "points": [[round(x, 2), round(y, 2), place[row[1]], ref, seat] for row, (x, y, ref, seat) in placed],
        "lots": bool(lots),
    }


def _lot_spots(lots, homes):
    """{business id: (x, y, lot index, on a seat)}."""
    spots = {}
    for i, home in (homes or {}).items():
        if home.get("b") and i < len(lots):
            q = lots[i]["q"]
            spots[home["b"]] = (sum(q[0::2]) / 4, sum(q[1::2]) / 4, i, int(bool(lots[i].get("seat"))))
    return spots


def _block_spots(settlement, data, rows):
    """{business id: (x, y, business id, 0)} for a city drawn in blocks:
    along the trade street, or in the district's blocks in turn, a little
    off the middle."""
    vertices = data["vertices"]
    blocks = {}
    for cell in data["cells"]:
        if cell["k"] in ("town", "plaza"):
            blocks.setdefault(cell["d"], []).append([vertices[v] for v in cell["v"]])
    rng = make_rng(settlement.seed, "town map", "symbols")
    for cells in blocks.values():
        rng.shuffle(cells)
    lines = {(street["d"], street["trade"]): street["points"] for street in data["streets"]}
    turn, spots = Counter(), {}
    for pk, _symbol, _name, district, street_district, trade in rows:
        line = lines.get((street_district, trade)) if trade else None
        along, corner, towards = rng.random(), rng.random(), rng.uniform(0, 0.6)
        if line:
            (ax, ay), (bx, by) = line[0], line[-1]
            spots[pk] = (ax + (bx - ax) * along, ay + (by - ay) * along, pk, 0)
        elif blocks.get(district):
            cells = blocks[district]
            poly = cells[turn[district] % len(cells)]
            turn[district] += 1
            cx, cy = (sum(p[k] for p in poly) / len(poly) for k in (0, 1))
            vx, vy = poly[int(corner * len(poly))]
            spots[pk] = (cx + (vx - cx) * towards, cy + (vy - cy) * towards, pk, 0)
    return spots


# --- the owner's markers --------------------------------------------------------------------

def marker_row(settlement, marker):
    """A marker for the script. stale: the map was redrawn since it was
    placed, so it may stand beside what it was meant for."""
    return {"id": marker.pk, "name": marker.name, "symbol": marker.symbol, "text": marker.text,
            "x": marker.x, "y": marker.y, "stale": marker.map_fingerprint != settlement.map_fingerprint}


def marker_rows(settlement):
    return [marker_row(settlement, marker) for marker in settlement.map_markers.all()]


def rescale_markers(settlement, old, new):
    """The map was redrawn: where the town grew or shrank, the markers move
    out or in with it."""
    before, after = (old or {}).get("town_radius"), new.get("town_radius")
    if not before or not after or before == after:
        return
    for marker in settlement.map_markers.all():
        marker.x, marker.y = marker.x * after / before, marker.y * after / before
        marker.save(update_fields=["x", "y"])

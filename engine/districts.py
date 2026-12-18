"""Districts: how a settlement from small town up is divided.

Pure Python with seeded randomness; no Django. The district types are
rules.DistrictType (rules/data/srd/district_types.json), passed in as a
catalogue: {slug: {"name", "weight" (after its weight rules), "rings",
"wealth", "wealth_spread", "min_size", "minimum", "max_count", "max_share",
"racial", "waterfront", "names"}}.

Districts follow from the settlement's inputs and figures alone (population,
race counts, sliders, tags), never from its people, so they work for every
size up to 2,000,000 (docs/generator-design.md, "Districts"):
1. How many (district_count): the population divided by the inhabitants
   per district (a rules setting), rounded up, x a little noise, at least 2.
2. Which types (draw_types): the types with a minimum first (market, craft
   quarter, docks), then racial quarters by the segregation slider, then
   the rest by weight within their caps.
3. Layout (plan_layout, place_rings, place_angles, neighbours): walls, the
   water side or the river, a ring for each district (centre, inner,
   outer, outside the walls) and a direction from the centre; neighbours
   follow from rings and directions. This is what the town map lays out.
4. Wealth, size (adults) and a name for each district.
5. Businesses (place_businesses, step 2): each trade's businesses split
   over the districts, clumping with noise; streets (street_names) where a
   district has a few of one trade.
"""
import math

from engine.apportion import apportion
from engine.demographics import COMMUNITY_SIZE_NAMES, community_size, size_minimum
from engine.rng import make_rng, weighted_choice

FIRST_SIZE = "Small town"         # districts from here up
DEFAULT_PER_DISTRICT = 3_000      # adults per district (rules setting)
MIN_DISTRICTS = 2
COUNT_NOISE = (0.9, 1.1)
SIZE_SPREAD = (0.6, 1.4)          # a district's size against the average

CENTRE, INNER, OUTER, OUTSIDE = 0, 1, 2, 3
RINGS = (CENTRE, INNER, OUTER, OUTSIDE)
CENTRE_SHARE = 0.05               # of all districts, at least one
OUTSIDE_SHARE = 0.15              # walled towns only, from 3 districts
INNER_SHARE = 0.4                 # of the rest; the others are outer

# Walls: the chance by size, raised by tags and militarization; a fortress
# is always walled.
WALL_CHANCE = {"Small town": 0.45, "Large town": 0.6, "Small city": 0.75, "Large city": 0.85,
               "Metropolis": 0.9}
WALL_TAGS = {"frontier": 0.25, "war-torn": 0.25, "monster-threatened": 0.25, "bandit-country": 0.15,
             "capital": 0.15}
WALL_MILITARIZATION = 0.6         # (slider - 50) / 100 x this
# The owner's layout choices (Settlement.layout_options); a missing key
# means "decide for me". Walls: always or never; castle: a castle district
# always or never; outside: no districts outside the walls, or many (a
# shanty town); gates: half or twice the usual number.
LAYOUT_OPTIONS = {
    "walls": ("walled", "open"),
    "castle": ("yes", "no"),
    "outside": ("none", "many"),
    "gates": ("few", "many"),
}
OUTSIDE_SHARES = {"none": 0.0, "many": 0.35}
CASTLE = "castle"
ALWAYS_WALLED = "fortress"

# Racial quarters: a race other than the largest, with at least this share,
# once segregation is above the threshold.
QUARTER_MIN_SHARE = 0.05
QUARTER_SEGREGATION = 60

WEALTH_SLIDER_SHIFT = 0.5         # (slider - 50) x this

# Trade groups of business types (BusinessType.trade_group): what district
# types draw. In the order the rules editor lists them.
TRADE_GROUPS = (
    "food", "lodging", "cloth", "metal", "building", "luxury", "learned", "magic", "trade",
    "religious", "civic", "military", "maritime", "farming", "service", "crime", "entertainment",
)

# Compass directions for names: angle 0 is east, counting anticlockwise.
DIRECTIONS = ("East", "Northeast", "North", "Northwest", "West", "Southwest", "South", "Southeast")
ROMAN = ("", "", " II", " III", " IV", " V", " VI", " VII", " VIII", " IX", " X")


def has_districts(population):
    """Whether a settlement of this size is divided into districts."""
    return population >= size_minimum(FIRST_SIZE)


def district_count(rng, population, per_district=DEFAULT_PER_DISTRICT):
    """How many districts: population / per_district rounded up, x noise,
    at least MIN_DISTRICTS. 0 below small town."""
    if not has_districts(population):
        return 0
    return max(MIN_DISTRICTS, round(math.ceil(population / per_district) * rng.uniform(*COUNT_NOISE)))


def _size_index(name):
    return COMMUNITY_SIZE_NAMES.index(name) if name in COMMUNITY_SIZE_NAMES else 0


def allowed_types(catalog, size):
    """The ordinary (not racial) types possible at this size: weight above 0."""
    here = _size_index(size)
    return {slug: t for slug, t in catalog.items()
            if t["weight"] > 0 and not t.get("racial") and _size_index(t.get("min_size") or FIRST_SIZE) <= here}


def racial_type(catalog, size):
    """The slug of the racial quarter type, or None."""
    here = _size_index(size)
    for slug in sorted(catalog):
        t = catalog[slug]
        if t.get("racial") and t["weight"] > 0 and _size_index(t.get("min_size") or FIRST_SIZE) <= here:
            return slug
    return None


def quarter_share(segregation):
    """The share of a race with a quarter that lives in it: half at the
    threshold, all at 100."""
    return 0.5 + 0.5 * max(0, segregation - QUARTER_SEGREGATION) / (100 - QUARTER_SEGREGATION)


def quarter_counts(race_counts, segregation, average_size, room):
    """{race: number of racial quarters}: races other than the largest with
    at least QUARTER_MIN_SHARE, once segregation is above
    QUARTER_SEGREGATION. The share of the race living in its quarters rises
    from half at the threshold to all at 100. At most `room` in all."""
    if segregation <= QUARTER_SEGREGATION or room <= 0 or not race_counts:
        return {}
    total = sum(race_counts.values())
    largest = max(race_counts, key=lambda slug: (race_counts[slug], slug))
    living_in = quarter_share(segregation)
    result = {}
    for slug in sorted(race_counts, key=lambda s: (-race_counts[s], s)):
        if slug == largest or race_counts[slug] < QUARTER_MIN_SHARE * total:
            continue
        # A quarter needs at least half a district's worth of residents.
        residents = race_counts[slug] * living_in
        count = min(room, max(1, round(residents / average_size))) if residents >= average_size / 2 else 0
        if count:
            result[slug] = count
            room -= count
    return result


def _cap(t, n):
    """How many districts of a type there may be among n."""
    caps = [n]
    if t.get("max_count"):
        caps.append(t["max_count"])
    if t.get("max_share"):
        caps.append(max(1, math.ceil(t["max_share"] * n)))
    return max(min(caps), t.get("minimum") or 0)


def draw_types(rng, n, catalog, size, race_counts=None, segregation=50, castle=None):
    """The type of each district: [(type slug, race slug or None)], n long.

    1. The types with a minimum in the centre (the market).
    2. Racial quarters (quarter_counts), so a segregated small town has one.
    3. The other types with a minimum, inner rings first (craft quarter,
       docks ...), as many as fit.
    4. The rest by weight, each type within its cap (max_count, max_share);
       when every type is full, by weight alone.
    castle: "yes" (always a castle district, at any size) or "no" (never)."""
    allowed = allowed_types(catalog, size)
    if castle == "no":
        allowed.pop(CASTLE, None)
    elif castle == "yes" and CASTLE in catalog:
        allowed[CASTLE] = dict(catalog[CASTLE], minimum=max(1, catalog[CASTLE].get("minimum") or 0),
                               weight=max(catalog[CASTLE]["weight"], 0.01))
    required = []
    for slug in sorted(allowed, key=lambda s: (allowed[s]["rings"][0], -allowed[s]["weight"], s)):
        required.extend([(slug, None)] * (allowed[slug].get("minimum") or 0))
    centre = [entry for entry in required if allowed[entry[0]]["rings"][0] == CENTRE]
    result = centre[:n]

    quarter = racial_type(catalog, size)
    if quarter and race_counts:
        average = sum(race_counts.values()) / n
        for race, count in quarter_counts(race_counts, segregation, average, n - len(result)).items():
            result.extend([(quarter, race)] * count)
    result += [entry for entry in required if entry not in centre][:n - len(result)]

    used = {}
    for slug, _race in result:
        used[slug] = used.get(slug, 0) + 1
    while len(result) < n and allowed:
        weights = {slug: t["weight"] for slug, t in allowed.items() if used.get(slug, 0) < _cap(t, n)}
        if not weights:
            weights = {slug: t["weight"] for slug, t in allowed.items()}
        slug = weighted_choice(rng, weights)
        used[slug] = used.get(slug, 0) + 1
        result.append((slug, None))
    return result


def is_walled(rng, size, tags, militarization):
    """Whether the settlement has town walls."""
    if ALWAYS_WALLED in tags:
        return True
    chance = WALL_CHANCE.get(size, 0)
    chance += sum(bonus for tag, bonus in WALL_TAGS.items() if tag in tags)
    chance += (militarization - 50) / 100 * WALL_MILITARIZATION
    return rng.random() < min(1.0, max(0.0, chance))


def plan_layout(rng, size, tags, militarization, options=None):
    """The town's frame: {"walled", "water_side" (angle or None), "river"
    (the angle it flows towards, or None), "island", and "gates" when the
    owner chose few or many}. Angles in degrees, 0 east, anticlockwise.
    options: the owner's layout choices (LAYOUT_OPTIONS)."""
    options = options or {}
    walled = is_walled(rng, size, tags, militarization)  # drawn always, so the seed's other draws stay
    if options.get("walls") in ("walled", "open"):
        walled = options["walls"] == "walled"
    island = "island" in tags
    water_side = round(rng.uniform(0, 360), 1) if (tags & {"coastal", "lake", "delta"}) and not island else None
    river = round(rng.uniform(0, 360), 1) if tags & {"river", "delta"} else None
    layout = {"walled": walled, "water_side": water_side, "river": river, "island": island}
    if options.get("gates") in LAYOUT_OPTIONS["gates"]:
        layout["gates"] = options["gates"]
    return layout


def ring_capacities(n, walled, outside_share=OUTSIDE_SHARE):
    """How many districts each ring holds: {ring: count}."""
    centre = max(1, round(n * CENTRE_SHARE))
    outside = round(n * outside_share) if walled and n >= 3 else 0
    rest = n - centre - outside
    inner = round(rest * INNER_SHARE)
    return {CENTRE: centre, INNER: inner, OUTER: rest - inner, OUTSIDE: outside}


def place_rings(rng, types, catalog, walled, outside_share=OUTSIDE_SHARE):
    """The ring of each district (same order as `types`). Each takes the
    first of its type's rings with room left, otherwise the nearest ring
    with room; without walls "outside the walls" means the outer ring."""
    n = len(types)
    room = ring_capacities(n, walled, outside_share)
    order = list(range(n))
    rng.shuffle(order)
    order.sort(key=lambda i: (len(catalog[types[i][0]]["rings"]), catalog[types[i][0]]["rings"][0]))
    rings = [None] * n
    for i in order:
        wanted = [r if walled or r != OUTSIDE else OUTER for r in catalog[types[i][0]]["rings"]]
        free = [r for r in wanted if room[r] > 0]
        if not free:
            free = sorted((r for r in RINGS if room[r] > 0), key=lambda r: (abs(r - wanted[0]), -r))
        rings[i] = free[0]
        room[free[0]] -= 1
    return rings


def _gap(a, b):
    """The angle between two directions, 0-180."""
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _water_angles(layout):
    """The directions in which the water lies: the coast or lake side, both
    banks of the river."""
    angles = []
    if layout.get("water_side") is not None:
        angles.append(layout["water_side"])
    if layout.get("river") is not None:
        angles.extend([layout["river"], (layout["river"] + 180) % 360])
    return angles


def place_angles(rng, types, rings, catalog, layout):
    """The direction of each district from the centre (degrees). Each ring's
    districts are spread evenly round it from a random start; waterfront
    types take the places nearest the water first, the others the rest at
    random. A ring with one district sits at the centre (angle 0)."""
    angles = [0.0] * len(types)
    water = _water_angles(layout)
    for ring in RINGS:
        members = [i for i, r in enumerate(rings) if r == ring]
        k = len(members)
        if k == 0:
            continue
        if k == 1 and ring == CENTRE:
            angles[members[0]] = 0.0
            continue
        rng.shuffle(members)
        front = [i for i in members if catalog[types[i][0]].get("waterfront")] if water else []
        # With waterfront districts one place faces the water exactly.
        start = water[rng.randrange(len(water))] if front else rng.uniform(0, 360 / k)
        slots = [(start + j * 360 / k) % 360 for j in range(k)]
        for i in front:
            best = min(slots, key=lambda a: (min(_gap(a, w) for w in water), a))
            slots.remove(best)
            angles[i] = round(best, 1)
        rest = [i for i in members if i not in front]
        rng.shuffle(slots)
        for i, angle in zip(rest, slots):
            angles[i] = round(angle, 1)
    return angles


def neighbours(rings, angles):
    """[[indexes]]: districts next to each other in a ring, and those of
    neighbouring (non-empty) rings whose stretches of the circle overlap."""
    n = len(rings)
    count = {ring: rings.count(ring) for ring in RINGS}
    width = {ring: 360 / count[ring] for ring in RINGS if count[ring]}
    present = [ring for ring in RINGS if count[ring]]
    result = [set() for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            ri, rj = rings[i], rings[j]
            if ri == rj:
                k = count[ri]
                touching = k <= 3 or _gap(angles[i], angles[j]) < width[ri] * 1.5 - 1e-6
            elif abs(present.index(ri) - present.index(rj)) == 1:
                touching = _gap(angles[i], angles[j]) < (width[ri] + width[rj]) / 2 - 1e-6
            else:
                touching = False
            if touching:
                result[i].add(j)
                result[j].add(i)
    return [sorted(s) for s in result]


def district_wealth(rng, t, wealth_slider):
    """A district's wealth 0-100: its type's, moved by the wealth slider, with noise."""
    value = t["wealth"] + (wealth_slider - 50) * WEALTH_SLIDER_SHIFT + rng.gauss(0, t.get("wealth_spread", 10))
    return max(0, min(100, round(value)))


def direction(angle):
    """The compass direction of an angle: "North", "Southeast" ..."""
    return DIRECTIONS[round((angle % 360) / 45) % 8]


def district_names(rng, types, rings, angles, catalog, race_names):
    """A name for each district from its type's patterns ("{dir}" the
    direction, "{race}" the race of a racial quarter), no two alike; when a
    type's names run out, the first again with a number ("Craft Quarter II")."""
    used = set()
    repeats = {}
    names = []
    for i, (slug, race) in enumerate(types):
        patterns = list(catalog[slug].get("names") or [catalog[slug]["name"]])
        if rings[i] == CENTRE:
            patterns = [p for p in patterns if "{dir}" not in p] or patterns
        values = {"dir": direction(angles[i]), "race": race_names.get(race, race or "")}
        candidates = [p.format(**values) for p in patterns]
        free = [c for c in candidates if c not in used]
        if free:
            name = free[rng.randrange(len(free))]
        else:
            base = candidates[0]
            repeats[base] = repeats.get(base, 1) + 1
            number = repeats[base]
            name = base + (ROMAN[number] if number < len(ROMAN) else f" {number}")
        used.add(name)
        names.append(name)
    return names


def plan_districts(seed, population, catalog, tags, parameters, race_counts=None, race_names=None,
                   per_district=DEFAULT_PER_DISTRICT, options=None):
    """The districts of a settlement: (layout, [district]). Each district is
    {"number", "type", "race", "name", "ring", "angle", "wealth", "adults",
    "neighbours" (numbers)}, numbered by ring and then by angle. Empty below
    small town or without district types.

    tags: the full tag set; parameters: the effective sliders; race_counts:
    {race slug: inhabitants}, for racial quarters."""
    size = community_size(population)
    n = district_count(make_rng(seed, "districts", "count"), population, per_district)
    if n == 0 or not allowed_types(catalog, size):
        return {}, []
    options = options or {}
    types = draw_types(make_rng(seed, "districts", "types"), n, catalog, size, race_counts,
                       parameters.get("segregation", 50), options.get("castle"))
    layout_rng = make_rng(seed, "districts", "layout")
    layout = plan_layout(layout_rng, size, tags, parameters.get("militarization", 50), options)
    rings = place_rings(layout_rng, types, catalog, layout["walled"],
                        OUTSIDE_SHARES.get(options.get("outside"), OUTSIDE_SHARE))
    angles = place_angles(layout_rng, types, rings, catalog, layout)

    # Numbered from the centre outwards, round each ring from the east.
    order = sorted(range(n), key=lambda i: (rings[i], angles[i], i))
    types = [types[i] for i in order]
    rings = [rings[i] for i in order]
    angles = [angles[i] for i in order]

    size_rng = make_rng(seed, "districts", "sizes")
    shares = {i: size_rng.uniform(*SIZE_SPREAD) for i in range(n)}
    # A racial quarter is as large as the share of its race that lives there.
    quarters = {}
    for slug, race in types:
        if race:
            quarters[race] = quarters.get(race, 0) + 1
    if quarters and race_counts:
        living_in = quarter_share(parameters.get("segregation", 50))
        average = population / n
        for i, (_slug, race) in enumerate(types):
            if race:
                shares[i] = max(0.2, race_counts.get(race, 0) * living_in / quarters[race] / average)
    adults = apportion(population, shares)
    wealth_rng = make_rng(seed, "districts", "wealth")
    wealth = [district_wealth(wealth_rng, catalog[slug], parameters.get("wealth", 50)) for slug, _r in types]
    names = district_names(make_rng(seed, "districts", "names"), types, rings, angles, catalog,
                           race_names or {})
    links = neighbours(rings, angles)
    districts = [
        {"number": i + 1, "type": types[i][0], "race": types[i][1], "name": names[i], "ring": rings[i],
         "angle": angles[i], "wealth": wealth[i], "adults": adults[i],
         "neighbours": [j + 1 for j in links[i]]}
        for i in range(n)
    ]
    return layout, districts


# --- Businesses in districts (step 2) ---------------------------------------------

BASE_PULL = 0.15                  # every district draws every trade a little
NUISANCE_RING = {CENTRE: 0.05, INNER: 0.3, OUTER: 1.0, OUTSIDE: 2.0}
DOWNSTREAM = 0.5                  # nuisance trades: up to x1.5 downstream, x0.5 upstream
RICH_GROUPS = ("luxury", "magic", "learned")   # drawn to wealthy districts
POOR_GROUPS = ("crime",)                        # drawn to poor ones
WEALTH_PULL = 1.5                 # (wealth / 50) ** this
CLUSTERING = 1.0                  # Dirichlet concentration per district
GUILD_CLUSTERING = 0.5            # x this for trades with a guild: they keep together
# How a trade spreads over the districts (BusinessType.placement):
# "quarter" by the district types' trade weights, clustering; "neighbourhood"
# with the people, as everyday places do (taverns, bakers, chapels,
# theatres), the type's weight adding only a little; "travellers" at the
# market, the gates and outside the walls (inns, stables, caravanserais).
PLACEMENTS = ("quarter", "neighbourhood", "travellers")
NEIGHBOURHOOD_WEIGHT = 0.25       # how much the district type's weight still adds
NEIGHBOURHOOD_SPREAD = 6.0        # x the concentration: they hardly clump
TRAVELLERS_RING = {CENTRE: 1.2, INNER: 0.7, OUTER: 1.5, OUTSIDE: 2.0}
TRAVELLERS_SPREAD = 4.0
STREET_SHARE = (0.45, 0.85)       # the chance of each business to lie on its trade's street
# Everyday and travellers' trades (taverns, inns) serve the whole district,
# so their street holds only a few; the others are spread through it.
STREET_GATHER = 4
# Street names (street_candidates): suffixes, endings and words a little
# like real medieval ones; themes by trade group, so a street of tailors may
# be Needle Lane or Thimble Row.
STREET_SUFFIXES = ("Street", "Lane", "Row", "Alley", "Way", "Yard", "Gate", "Close", "Court", "Walk",
                   "Passage", "Wynd", "Steps", "Hill")
STREET_PREFIXES = ("Upper", "Lower", "Little", "Great", "Old", "New", "Back", "Long", "High")
STREET_ADJECTIVES = ("Crooked", "Narrow", "Broad", "Steep", "Dark", "Muddy", "Shady", "Winding", "Cobbled",
                     "Twisting", "Low", "Bent", "Hidden", "Quiet", "Busy", "Gilded", "Sooty")
STREET_SIGNS = ("Swan", "Bell", "Cock", "Rose", "Lamb", "Dragon", "Unicorn", "Hart", "Griffin", "Mitre", "Key",
                "Star", "Moon", "Crown", "Boar", "Falcon", "Raven", "Lion", "Mermaid", "Three Crowns")
COMPOUND_ENDINGS = ("gate", "wick", "hythe", "side", "ward", "row", "garth")
PLACE_ENDINGS = ("Hill", "End", "Green", "Cross", "Corner", "Steps", "Market", "Field")
AGENT_ENDINGS = ("er", "or", "ar", "ist", "smith", "wright", "ess", "ain", "ier", "man")
STREET_THEMES = {
    "food": ("Pudding", "Honey", "Bread", "Oven", "Cheese", "Pie", "Pepper", "Mustard", "Salt", "Flour"),
    "lodging": ("Tankard", "Barrel", "Flagon", "Hop", "Malt", "Cask", "Bottle", "Cup"),
    "cloth": ("Needle", "Thimble", "Spindle", "Shuttle", "Loom", "Bobbin", "Fleece", "Wool", "Thread", "Silk"),
    "metal": ("Hammer", "Anvil", "Forge", "Iron", "Bellows", "Cinder", "Spark", "Tongs", "Nail", "Ember"),
    "building": ("Plumb", "Mortar", "Adze", "Chisel", "Timber", "Beam", "Lath", "Stone", "Brick", "Saw"),
    "luxury": ("Gold", "Silver", "Pearl", "Velvet", "Amber", "Ivory", "Garnet", "Jewel"),
    "learned": ("Quill", "Ink", "Scroll", "Lantern", "Paternoster", "Vellum", "Book", "Owl"),
    "magic": ("Wand", "Star", "Moon", "Crystal", "Rune", "Comet", "Phial", "Sigil"),
    "trade": ("Coin", "Scale", "Ledger", "Penny", "Ducat", "Bale", "Wharf", "Weigh"),
    "religious": ("Bell", "Candle", "Saints", "Pilgrim", "Abbey", "Censer", "Chantry", "Prior"),
    "civic": ("Crown", "Seal", "Charter", "Court", "Mace", "Sheriff"),
    "military": ("Spear", "Shield", "Drum", "Banner", "Pike", "Helm"),
    "maritime": ("Anchor", "Rope", "Tide", "Gull", "Keel", "Oar", "Pier", "Herring"),
    "farming": ("Barley", "Plough", "Sheaf", "Furrow", "Hay", "Haystack", "Orchard", "Ox"),
    "service": ("Basin", "Kettle", "Lamp", "Bucket", "Broom", "Soap"),
    "entertainment": ("Fiddle", "Mask", "Dice", "Juggler", "Lute", "Jester"),
}


def business_pull(district, t, info, layout):
    """How strongly one district draws one trade: its type's weight for the
    trade group (plus a little for every district) x its size x where it
    lies (nuisance trades: outward and downstream) x its wealth (luxury
    trades: rich districts; crime: poor ones). By the trade's placement
    (PLACEMENTS): everyday places follow the people, travellers' ones the
    market and the gates."""
    weight = t.get("trades", {}).get(info["group"], 0)
    placement = info.get("placement") or "quarter"
    if placement == "neighbourhood":
        pull = (1 + NEIGHBOURHOOD_WEIGHT * weight) * district["adults"]
    elif placement == "travellers":
        pull = (0.6 + 0.5 * weight) * district["adults"] * TRAVELLERS_RING[district["ring"]]
    else:
        pull = (weight + BASE_PULL) * district["adults"]
    if info.get("nuisance"):
        pull *= NUISANCE_RING[district["ring"]]
        if layout.get("river") is not None and district["ring"] != CENTRE:
            pull *= 1 + DOWNSTREAM * math.cos(math.radians(district["angle"] - layout["river"]))
    wealth = max(district["wealth"], 1)
    if info["group"] in RICH_GROUPS:
        pull *= (wealth / 50) ** WEALTH_PULL
    elif info["group"] in POOR_GROUPS:
        pull *= (max(100 - wealth, 1) / 50) ** WEALTH_PULL
    return pull


def _split(total, shares):
    """total whole units by shares (largest remainder; ties to the first)."""
    whole = sum(shares)
    if total == 0 or whole <= 0:
        return [0] * len(shares)
    exact = [total * s / whole for s in shares]
    counts = [int(x) for x in exact]
    left = total - sum(counts)
    for i in sorted(range(len(shares)), key=lambda i: (-(exact[i] - counts[i]), i))[:left]:
        counts[i] += 1
    return counts


def place_businesses(seed, districts, type_counts, info, catalog, layout, development=50, guild_types=()):
    """How many businesses of each type each district has: a list (in the
    order of `districts`) of {type slug: count}.

    Type by type, the count is split over the districts by a Dirichlet-
    multinomial draw (a Pólya urn): shares from Dirichlet(concentration x
    pull), then the businesses by those shares. A low concentration makes
    a trade clump into a few districts, a high one spreads it by pull alone;
    the concentration rises with development and is lower for guild trades.

    info: {type slug: {"group", "nuisance", "placement"}}; catalog: the district types."""
    result = [{} for _ in districts]
    if not districts:
        return result
    spread = CLUSTERING * len(districts) * 2 ** ((development - 50) / 50)
    for slug in sorted(type_counts):
        count = type_counts[slug]
        if count <= 0:
            continue
        rng = make_rng(seed, "district businesses", slug)
        pulls = [business_pull(d, catalog[d["type"]], info.get(slug, {"group": ""}), layout) for d in districts]
        whole = sum(pulls)
        placement = info.get(slug, {}).get("placement") or "quarter"
        concentration = spread * (GUILD_CLUSTERING if slug in guild_types else 1) * (
            NEIGHBOURHOOD_SPREAD if placement == "neighbourhood" else TRAVELLERS_SPREAD if placement == "travellers" else 1)
        shares = [rng.gammavariate(concentration * p / whole, 1) if p > 0 else 0.0 for p in pulls]
        if sum(shares) <= 0:  # every draw underflowed: the strongest pull takes them
            shares = [1.0 if p == max(pulls) else 0.0 for p in pulls]
        for i, n in enumerate(_split(count, shares)):
            if n:
                result[i][slug] = n
    return result


def street_members(rng, count, placement="quarter"):
    """How many of a district's `count` businesses of a trade lie on its
    street: each with a chance drawn between STREET_SHARE, at least 2, at
    most STREET_GATHER for trades placed in every neighbourhood or by the
    travellers (PLACEMENTS). The others are spread through the district."""
    share = rng.uniform(*STREET_SHARE)
    on = sum(1 for _ in range(count) if rng.random() < share)
    on = max(min(2, count), min(count, on))
    if (placement or "quarter") != "quarter":
        on = min(on, STREET_GATHER)
    return on


def _plural(word):
    return word + ("es" if word.endswith(("s", "sh", "ch", "x")) else "s")


def is_agent(word):
    """Whether a street word names the people of a trade (Tailor, Cordwainer,
    Smith), so "Tailors' Row" and "Street of the Tailors" read well; goods
    (Bread, Fish, Salt) do not."""
    return word.lower().endswith(AGENT_ENDINGS)


def street_candidates(rng, word, group):
    """Possible names for a street of one trade, best first: a mini-generator
    of weighted patterns. Some come from the trade's word ("Cooper Lane",
    "Coopers' Row", "Coopergate"), some from its trade group's themes
    ("Needle Lane", "Thimble Row"), some are what streets are called anyway
    ("Crooked Lane", "Swan Alley", "Old Cooper Row")."""
    themes = STREET_THEMES.get(group, ())
    patterns = [("word", 3), ("theme", 3 if themes else 0), ("agent", 3 if is_agent(word) else 0),
                ("of the", 1 if is_agent(word) else 0), ("compound", 1), ("place", 1), ("adjective", 1),
                ("old word", 1), ("sign", 1)]
    names = []
    for _round in range(40):
        kind = weighted_choice(rng, dict(patterns))
        suffix = rng.choice(STREET_SUFFIXES)
        if kind == "word":
            names.append(f"{word} {suffix}")
        elif kind == "theme":
            names.append(f"{rng.choice(themes)} {suffix}")
        elif kind == "agent":
            names.append(f"{_plural(word)}' {suffix}")
        elif kind == "of the":
            names.append(f"{rng.choice(('Street', 'Row', 'Lane', 'Yard'))} of the {_plural(word)}")
        elif kind == "compound":
            base = rng.choice(themes) if themes and rng.random() < 0.5 else word
            names.append(f"{base}{rng.choice(COMPOUND_ENDINGS)}")
        elif kind == "place":
            base = rng.choice(themes) if themes and rng.random() < 0.5 else word
            names.append(f"{base} {rng.choice(PLACE_ENDINGS)}")
        elif kind == "adjective":
            names.append(f"{rng.choice(STREET_ADJECTIVES)} {suffix}")
        elif kind == "old word":
            names.append(f"{rng.choice(STREET_PREFIXES)} {word} {suffix}")
        else:
            names.append(f"{rng.choice(STREET_SIGNS)} {suffix}")
    return list(dict.fromkeys(names))


def street_names(seed, districts, placed, trades, minimum):
    """The streets: {(district index, type slug): (name, businesses on it)}
    wherever a district has at least `minimum` businesses of a trade with a
    street word. Not all of them lie on it (street_members). Names come from
    street_candidates and are unique in the settlement.

    trades: {type slug: {"street": word, "group": trade group, "placement"}}."""
    rng = make_rng(seed, "streets")
    used = set()
    streets = {}
    for i in range(len(districts)):
        for slug in sorted(placed[i]):
            info = trades.get(slug) or {}
            word = info.get("street")
            if not word or placed[i][slug] < minimum:
                continue
            on = street_members(rng, placed[i][slug], info.get("placement"))
            candidates = street_candidates(rng, word, info.get("group", ""))
            name = next((c for c in candidates if c not in used), None)
            if name is None:
                fallback = [f"{p} {word} {x}" for p in STREET_PREFIXES for x in STREET_SUFFIXES]
                name = next((c for c in fallback if c not in used), f"{word} {STREET_SUFFIXES[0]} {len(used)}")
            used.add(name)
            streets[(i, slug)] = (name, on)
    return streets


def validate_district_type(data):
    """Raise ValueError if a district type's lists are malformed."""
    rings = data.get("rings")
    if not isinstance(rings, list) or not rings or not all(isinstance(r, int) and r in RINGS for r in rings):
        raise ValueError("rings must be a non-empty list of 0 (centre), 1 (inner), 2 (outer), 3 (outside the walls)")
    names = data.get("names") or []
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
        raise ValueError("names must be a list of texts")
    for name in names:
        try:
            name.format(dir="North", race="Dwarf")
        except (KeyError, IndexError, ValueError):
            raise ValueError(f"name {name!r}: only {{dir}} and {{race}} may be used")
    trades = data.get("trades") or {}
    if not isinstance(trades, dict):
        raise ValueError("trades must be a table of trade group -> weight")
    unknown = set(trades) - set(TRADE_GROUPS)
    if unknown:
        raise ValueError(f"trades: unknown trade group(s) {sorted(unknown)}")
    if not all(isinstance(v, (int, float)) and v >= 0 for v in trades.values()):
        raise ValueError("trades: every weight must be a number of 0 or more")

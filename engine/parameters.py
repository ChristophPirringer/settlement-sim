"""The settlement sliders and tags.

Rule models, the settlement form and the seed-data tests all take their
names from here, so a slider or tag is added in exactly one place.
"""

NEUTRAL_VALUE = 50  # "typical"; rules that scale with a slider have no effect here
MAX_VALUE = 100
# Allowed population range: a small hamlet up to a huge metropolis.
MIN_POPULATION = 10
MAX_POPULATION = 2_000_000

# Sliders: each 0 to 100. Internal name -> label shown to users.
PARAMETERS = {
    "wealth": "Wealth",
    "development": "Level of development",
    "militarization": "Militarization",
    "religiosity": "Religiosity",
    "magic": "Magic prevalence",
    "trade_access": "Trade access",
    "homogeneity": "Racial homogeneity",
    "segregation": "Racial segregation",
    "intermarriage": "Intermarriage acceptance",
    # How cut off the settlement is: high keeps grown children at home and
    # brings few newcomers (engine/families.py).
    "isolation": "Isolation",
}

# Tags: yes/no facts about a settlement, in groups. Internal name -> meaning.
# The settlement form shows one group after the other; climate is a single
# choice (TEMPERATE when none is chosen), the others any number.
TAG_GROUPS = {
    "climate": ("Climate", {
        "arctic": "Arctic: ice and permafrost",
        "cold": "Cold: long winters",
        "temperate": "Temperate",
        "warm": "Warm: mild winters, hot summers",
        "tropical": "Tropical: hot and wet",
        "arid": "Arid: hot and dry",
    }),
    "terrain": ("Terrain", {
        "plains": "Plains or grassland",
        "hills": "Hills",
        "mountain": "In the mountains",
        "forest": "In or beside a forest",
        "jungle": "In or beside a jungle",
        "marsh": "Marsh, fen or swamp",
        "desert": "In a desert",
        "tundra": "Tundra or glacier",
        "volcanic": "Near a volcano",
        "island": "On an island",
        "underground": "Built underground",
        "planar": "In a planar or wild-magic region",
    }),
    "water": ("Water", {
        "river": "On a river",
        "lake": "On a lake",
        "coastal": "On the coast",
        "delta": "On a river delta or estuary",
        "oasis": "At a spring or oasis",
    }),
    "conditions": ("Conditions", {
        "capital": "Capital or a lord's seat",
        "trade-route": "On a trade route or at a crossroads",
        "port": "A port",
        "frontier": "On a frontier or border",
        "fortress": "A fortress town",
        "mining-town": "A mining town",
        "university-town": "A university or academy town",
        "pilgrimage-site": "A pilgrimage site",
        "holy-city": "A holy city",
        "magical-nexus": "On a magical nexus or ley lines",
        "haunted": "Haunted or cursed",
        "monster-threatened": "Threatened by monsters",
        "bandit-country": "In bandit country",
        "war-torn": "War-torn or besieged",
        "plague": "Recently struck by plague or famine",
        "occupied": "Under foreign occupation",
        "boomtown": "A boomtown",
        "declining": "In decline",
        "polluted": "Heavily polluted land or water",
        "no-airships": "No airships in this world",
    }),
}
TEMPERATE = "temperate"
# Set by others, never chosen: "water" for any water and for a port; an
# island is also "coastal".
DERIVED_TAGS = {
    "water": "Has access to fresh or salt water",
    "harbour": "Has a harbour: on the sea, a river or a lake",
}
TAGS = {slug: label for _key, (_label, tags) in TAG_GROUPS.items() for slug, label in tags.items()}
TAGS.update(DERIVED_TAGS)
WATER_TAGS = {"river", "lake", "coastal", "delta", "oasis"}
HARBOUR_TAGS = {"river", "lake", "coastal", "delta"}  # where boats land (engine/harbour.py)

# Conditions that move the sliders (project decisions): added to the chosen
# value, kept within 0 to 100.
CONDITION_SHIFTS = {
    "capital": {"wealth": 10, "development": 10, "militarization": 5},
    "trade-route": {"trade_access": 20, "isolation": -15},
    "port": {"trade_access": 15, "isolation": -10},
    "frontier": {"militarization": 20, "isolation": 10},
    "fortress": {"militarization": 25},
    "mining-town": {"wealth": 5},
    "university-town": {"development": 15, "magic": 5},
    "pilgrimage-site": {"religiosity": 15, "isolation": -10},
    "holy-city": {"religiosity": 25},
    "magical-nexus": {"magic": 25},
    "haunted": {"religiosity": 10, "wealth": -5},
    "monster-threatened": {"militarization": 10, "wealth": -5},
    "bandit-country": {"trade_access": -15, "militarization": 5},
    "war-torn": {"wealth": -20, "militarization": 15, "trade_access": -15},
    "plague": {"wealth": -10, "religiosity": 10},
    "occupied": {"militarization": 15, "wealth": -5},
    "boomtown": {"wealth": 10, "isolation": -20},
    "declining": {"wealth": -15, "development": -5},
}


def full_tags(tags):
    """The tags with the derived ones and the default climate added."""
    tags = set(tags)
    if not tags & set(TAG_GROUPS["climate"][1]):
        tags.add(TEMPERATE)
    if "island" in tags:
        tags.add("coastal")
    if tags & WATER_TAGS or "port" in tags:
        tags.add("water")
    if tags & HARBOUR_TAGS:
        tags.add("harbour")
    return tags


def shift_parameters(values, tags):
    """Slider values moved by the settlement's conditions (CONDITION_SHIFTS)."""
    values = dict(values)
    for tag in sorted(tags):
        for name, shift in CONDITION_SHIFTS.get(tag, {}).items():
            values[name] = max(0, min(MAX_VALUE, values[name] + shift))
    return values


def with_defaults(overrides):
    """Return values for every slider: the given ones, the rest at 50.

    Raises ValueError for an unknown slider name or a value outside 0 to 100,
    so a typo in a name never passes silently.
    """
    unknown = set(overrides) - set(PARAMETERS)
    if unknown:
        raise ValueError(f"Unknown parameter(s): {sorted(unknown)}")

    values = {name: NEUTRAL_VALUE for name in PARAMETERS}
    values.update(overrides)

    for name, value in values.items():
        if not 0 <= value <= MAX_VALUE:
            raise ValueError(f"{name} must be between 0 and {MAX_VALUE}, not {value}.")
    return values
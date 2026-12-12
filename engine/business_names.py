"""Names of businesses ("The Drowsy Badger", "Hobb's Smithy", "House Ambrell").

Pure Python with a seeded random generator (make_rng); no Django.

A business type's naming (rules.BusinessType.naming) gives a style, the
trade's own nouns ("Smithy", "Forge") and theme words ("Anvil", "Horseshoe"),
and how much likelier (or less likely) an owner's name is than usual. A type
without naming has no names: temples, offices, the watch and the like keep
"Temples #2".

1. Owner's name or not: with OWNER_CHANCE by community size (most in
   thorps and hamlets, least in a metropolis) x the type's "owner" factor,
   a business with an owner goes by the owner's name: "Hobb's Smithy",
   "The Marsh Bakehouse", "Marsh & Sons" (if the owner has a son),
   "Widow Tull's Bakehouse" (a widow), "Old Wat's Mill" (an old owner).
2. Otherwise a pattern of the style is filled from the type's words and
   the shared lists below (adjectives, colours, animals, sign objects,
   places; river, harbour, forest and mountain places only where the
   settlement has the tag).
3. A name is unique within the settlement: a name already taken is drawn
   again, and after MAX_TRIES the place or the owner is added.
"""

ADJECTIVES = [
    "Golden", "Silver", "Old", "Merry", "Jolly", "Crooked", "Laughing", "Sleeping", "Drowsy", "Wandering",
    "Proud", "Bold", "Lucky", "Wise", "Hungry", "Thirsty", "Dancing", "Singing", "Leaping", "Prancing",
    "Gilded", "Rusty", "Broken", "Twisted", "Lame", "Blind", "Weary", "Quiet", "Cheerful", "Honest",
    "Faithful", "Humble", "Noble", "Royal", "Little", "Great", "Fat", "Lean", "Tall", "Hidden",
    "Lost", "Hollow", "Painted", "Copper", "Iron", "Brass", "Velvet", "Silken", "Stout", "Gentle",
    "Grinning", "Frowning", "Winking", "Patient", "Stubborn", "Lazy", "Busy", "Clever", "Startled", "Restless",
    "Ancient", "Bright", "Shining", "Burning", "Frozen", "Thrifty", "Generous", "Careful", "Swift", "Steady",
]
COLOURS = [
    "Red", "Black", "White", "Green", "Blue", "Grey", "Golden", "Silver", "Scarlet", "Crimson",
    "Amber", "Russet", "Brown", "Azure", "Ivory", "Sable", "Copper", "Purple", "Yellow", "Dun",
]
ANIMALS = [
    "Lion", "Stag", "Hart", "Boar", "Bear", "Wolf", "Fox", "Badger", "Hare", "Hound",
    "Horse", "Pony", "Mare", "Bull", "Ox", "Ram", "Goat", "Swan", "Goose", "Duck",
    "Cock", "Hen", "Owl", "Raven", "Crow", "Magpie", "Falcon", "Hawk", "Eagle", "Heron",
    "Pike", "Salmon", "Trout", "Eel", "Dolphin", "Griffon", "Dragon", "Wyvern", "Unicorn", "Mermaid",
    "Pelican", "Peacock", "Otter", "Beaver", "Weasel", "Cat", "Dog", "Pig", "Sow", "Lamb",
    "Mule", "Donkey", "Lark", "Wren", "Robin", "Kingfisher", "Toad", "Frog", "Tortoise", "Hedgehog",
]
OBJECTS = [
    "Crown", "Key", "Bell", "Anchor", "Barrel", "Tankard", "Flagon", "Lantern", "Candle", "Shield",
    "Sword", "Axe", "Plough", "Wheel", "Harp", "Lute", "Drum", "Horn", "Sheaf", "Acorn",
    "Oak", "Rose", "Lily", "Thistle", "Apple", "Pear", "Grapes", "Moon", "Star", "Sun",
    "Castle", "Tower", "Bridge", "Gate", "Mill", "Ship", "Boot", "Glove", "Hat", "Cup",
    "Kettle", "Cauldron", "Anvil", "Hammer", "Needle", "Spindle", "Compass", "Quill", "Book", "Ring",
    "Feather", "Shell", "Arrow", "Bow", "Pipe", "Cask", "Saddle", "Stirrup", "Horseshoe", "Mitre",
]
PLURALS = [
    "Crowns", "Keys", "Bells", "Barrels", "Swans", "Cranes", "Feathers", "Horseshoes", "Tuns", "Pigeons",
    "Ravens", "Stars", "Roses", "Arrows", "Candles", "Lanterns", "Kings", "Fishes", "Acorns", "Cups",
]
NUMBERS = ["Two", "Three", "Four", "Five", "Seven", "Nine"]
PLACES = ["Market Square", "Bridge Street", "Northgate", "Southgate", "Eastgate", "Westgate", "Castle Hill",
          "Old Town", "Crossways", "Greenside", "Wellgate", "High Street", "Mill Lane", "Church Lane",
          "Chapel Row", "Elm Row", "Barley Lane", "Cheapside", "Tanner's Row", "Long Lane", "Cornhill",
          "Fish Street", "Smith's Yard", "Kingsway", "Lantern Lane", "Bell Alley", "Ropewalk Lane"]
TAG_PLACES = {
    "water": ["Riverside", "Fordham Street", "Weir Lane", "Waterside", "Bankside"],
    "coastal": ["Harbour Street", "Quayside", "Wharf Lane", "Seawall", "Saltmarsh"],
    "forest": ["Woodside", "Greenwood", "Oakwood", "Forest Edge"],
    "mountain": ["Highcrag", "Pass Road", "Stonefield", "Fellside"],
    "desert": ["Oasis", "Dune Road", "Sandgate"],
    "underground": ["Deepway", "Lower Hall", "Lamplight Row"],
    "river": ["Bridge Street", "Millrace", "Ferry Lane"],
    "lake": ["Lakeside", "Mere Lane", "Reed Bank"],
    "delta": ["Silt Quay", "Channel Row", "Sandbar Lane"],
    "oasis": ["Palm Row", "Spring Court", "Well Square"],
    "hills": ["Hillside", "Barrow Lane", "Downs Road"],
    "plains": ["Meadow Lane", "Wheatfield", "Common Road"],
    "marsh": ["Fen Lane", "Causeway", "Peat Row"],
    "jungle": ["Vine Street", "Canopy Walk", "Fern Row"],
    "tundra": ["Snowfield", "Frost Lane", "Lichen Row"],
    "volcanic": ["Ash Road", "Cinder Lane", "Hot Springs"],
    "port": ["Dock Street", "Customs Row", "Anchor Lane"],
    "trade-route": ["Caravan Road", "Crossroads", "Kingsway"],
    "capital": ["Crown Street", "Palace Row", "Royal Mile"],
    "university-town": ["College Lane", "Scholars' Row", "Inkwell Street"],
    "pilgrimage-site": ["Pilgrims' Way", "Shrine Road", "Penitent's Walk"],
    "fortress": ["Rampart Street", "Barbican Lane", "Bastion Row"],
    "mining-town": ["Pithead Lane", "Ore Street", "Slag Row"],
}
PREFIXES = ["Black", "Grey", "White", "Red", "Iron", "Stone", "Oak", "Ash", "Elm", "Thorn",
            "Hollow", "High", "Low", "Deep", "Long", "Cold", "Bright", "Moss", "Raven", "Wolf",
            "Hawk", "Fox", "Old", "New", "Green", "Copper", "Silver", "Gold", "Crow", "Holly"]
SUFFIXES = ["crag", "ridge", "dale", "ford", "brook", "wood", "field", "stone", "hill", "mere",
            "moor", "cliff", "combe", "fell", "holt", "bank", "marsh", "well", "barrow", "gate"]

# The patterns of each style. {trade} and {word} come from the type,
# {word2} is a second, different word; the rest from the lists above.
STYLES = {
    "sign": ["The {adj} {animal}", "The {colour} {animal}", "The {animal} and {object}", "The {colour} {object}",
             "The {adj} {object}", "The {number} {plural}", "The {word}", "The {adj} {word}",
             "The {animal} and {animal2}", "The {object} and {object2}"],
    "shop": ["The {adj} {word}", "The {colour} {word}", "{place} {trade}", "The {word} and {word2}",
             "{compound} {trade}", "The {word} at {place}"],
    "house": ["House {family}", "{family} & {family2}", "{family} Brothers", "The {place} {trade}",
              "The {adj} {word} {trade}", "{family}, {family2} & {family3}", "The {colour} {word} {trade}"],
    "band": ["The {colour} {word}", "The {adj} {word}", "The {word} of {place}", "The {number} {word}",
             "The {compound} {word}"],
    "site": ["{compound} {trade}", "{place} {trade}", "The {adj} {trade}", "{colour} {word} {trade}"],
    "boat": ["The {adj} {word}", "{adj} {word}", "The {colour} {word}", "The {word} of {place}",
             "The {animal}", "The {adj} {animal}"],
}
STYLE_NAMES = tuple(STYLES)
OWNER_PATTERNS = ["{family_s} {trade}", "{given_s} {trade}", "The {family} {trade}", "{given} {family_s} {trade}"]
# A band goes by its captain or master: "Marsh's Company".
OWNER_CHANCE = {"Thorp": 0.9, "Hamlet": 0.8, "Village": 0.65, "Small town": 0.5, "Large town": 0.35,
                "Small city": 0.25, "Large city": 0.2, "Metropolis": 0.15}
MAX_TRIES = 40


def possessive(name):
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _owner_patterns(owner):
    patterns = list(OWNER_PATTERNS)
    if not owner.get("family"):
        patterns = ["{given_s} {trade}", "The {given} {trade}"]
    if owner.get("sons") and owner.get("family"):
        patterns.append("{family} & Sons")
    if owner.get("daughters") and owner.get("family"):
        patterns.append("{family} & Daughters")
    if owner.get("widow") and owner.get("family"):
        patterns.append("Widow {family_s} {trade}")
    if owner.get("old"):
        patterns.append("Old {given_s} {trade}")
    return patterns


def _fill(rng, pattern, naming, places, owner, families):
    words = list(naming.get("words") or []) or ["Hearth"]
    trades = list(naming.get("trade") or []) or ["House"]
    picked = {}

    def distinct(pool, key, other):
        choices = [w for w in pool if w != picked.get(other)] or pool
        picked[key] = rng.choice(choices)
        return picked[key]

    others = [f for f in families if f != (owner or {}).get("family")] or ["Ambrell", "Corvin", "Marsh"]
    values = {}
    for key in ("adj", "colour", "animal", "animal2", "object", "object2", "plural", "number", "place",
                "compound", "word", "word2", "trade", "family", "family2", "family3", "given",
                "family_s", "given_s"):
        if "{" + key + "}" not in pattern:
            continue
        if key == "adj":
            values[key] = rng.choice(ADJECTIVES)
        elif key == "colour":
            values[key] = rng.choice(COLOURS)
        elif key in ("animal", "animal2"):
            values[key] = distinct(ANIMALS, key, "animal" if key == "animal2" else "animal2")
        elif key in ("object", "object2"):
            values[key] = distinct(OBJECTS, key, "object" if key == "object2" else "object2")
        elif key == "plural":
            values[key] = rng.choice(PLURALS)
        elif key == "number":
            values[key] = rng.choice(NUMBERS)
        elif key == "place":
            values[key] = rng.choice(places)
        elif key == "compound":
            values[key] = rng.choice(PREFIXES) + rng.choice(SUFFIXES)
        elif key in ("word", "word2"):
            values[key] = distinct(words, key, "word" if key == "word2" else "word2")
        elif key == "trade":
            values[key] = rng.choice(trades)
        elif key in ("family", "family2", "family3"):
            if key == "family" and owner and owner.get("family"):
                values[key] = owner["family"]
            else:
                used = {values.get("family"), values.get("family2")}
                values[key] = rng.choice([f for f in others if f not in used] or others)
        elif key == "given":
            values[key] = owner["given"]
        elif key == "family_s":
            values[key] = possessive(owner["family"])
        elif key == "given_s":
            values[key] = possessive(owner["given"])
    return pattern.format(**values)


def business_name(rng, naming, size, tags=(), owner=None, families=(), taken=()):
    """A name for one business, or "" if its type has none.

    naming: the type's {"style", "trade", "words", "owner", "patterns"};
    size: the community size name; tags: the settlement's terrain tags;
    owner: {"given", "family", "sons", "daughters", "widow", "old"} or None;
    families: family names of the settlement (for partners in a house name);
    taken: names already used in the settlement (lower case)."""
    if not naming or naming.get("style") not in STYLES:
        return ""
    style = naming["style"]
    places = PLACES + [p for tag in sorted(tags) for p in TAG_PLACES.get(tag, [])]
    chance = min(0.95, OWNER_CHANCE.get(size, 0.3) * naming.get("owner", 1.0))
    by_owner = bool(owner and owner.get("given")) and rng.random() < chance
    patterns = list(naming.get("patterns") or STYLES[style])
    if style == "house":
        families = list(families)
    name = ""
    for _ in range(MAX_TRIES):
        pattern = rng.choice(_owner_patterns(owner) if by_owner else patterns)
        name = _fill(rng, pattern, naming, places, owner if by_owner or "{family}" in pattern else None, families)
        if name.lower() not in taken:
            return name
    # Everything drawn was taken: set it apart by place, then by owner.
    for extra in [f"{name} at {p}" for p in places] + \
            ([f"{name} of {owner['given']} {owner.get('family', '')}".strip()] if owner else []):
        if extra.lower() not in taken:
            return extra
    return ""


def validate_naming(naming):
    """Raise ValueError if a business type's naming is malformed. Empty: no names."""
    if not naming:
        return
    if not isinstance(naming, dict):
        raise ValueError("naming must be an object")
    if naming.get("style") not in STYLES:
        raise ValueError(f"style must be one of {', '.join(STYLES)}")
    for key in ("trade", "words", "patterns"):
        value = naming.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            raise ValueError(f"{key} must be a list of texts")
    if not naming.get("trade"):
        raise ValueError("trade must name at least one trade noun, e.g. [\"Smithy\"]")
    owner = naming.get("owner", 1.0)
    if not isinstance(owner, (int, float)) or owner < 0:
        raise ValueError("owner is a factor, 0 or more")
    for pattern in naming.get("patterns", []):
        try:
            pattern.format(**{k: "x" for k in ("adj", "colour", "animal", "animal2", "object", "object2",
                                                "plural", "number", "place", "compound", "word", "word2",
                                                "trade", "family", "family2", "family3", "given",
                                                "family_s", "given_s")})
        except (KeyError, IndexError, ValueError):
            raise ValueError(f"pattern {pattern!r} uses an unknown placeholder")

"""What people look like: height, weight, colours, face, hair, age, clothes and
marks. Pure Python, no Django; see docs/generator-design.md, "Looks and
portraits". Nothing is stored: all of it follows from the seed, the person's
number, their ancestors and what they own and do.

Every inherited trait has two values, one from each parent. A child gets one
of the two values of its mother and one of its father's, and shows a mixture
of both that may lean to either side. Those whose parents are unknown draw
theirs at random.

All races of the 3.5 Player's Handbook have looks (RACES); a race added later
has none until it gets a row there.
"""
from . import armour as armours
from .character_description import POOR, RICH
from .drawing import mix
from .jewellery import choose, words
from .livery import words as livery_words
from .portrait import TYPES
from .weapons import WORDS as WEAPON_WORDS, slung
from .rng import make_rng

# The shape of the face, each -1 to 1 (engine/portrait.py Face).
SHAPE = ("face_width", "face_length", "jaw", "chin", "cheekbones", "forehead", "eye_size", "eye_tilt", "eye_spacing", "eye_fold",
         "brows", "brow_arch", "brow_height", "nose_width", "nose_length", "nose_bridge", "nose_bend", "mouth_width",
         "mouth_curve", "lips", "ears")
OTHER = ("height", "grey", "bald", "beard", "freckles", "hair", "red", "curl", "eyes", "eye_hue", "tone", "warm", "elf_eyes", "elf_hair",
         "rare_eyes", "rare_hair", "cast")
SPECIAL = ("elf_eyes", "elf_hair", "rare_eyes", "rare_hair", "cast")  # 0 in those who have not got them
YES_OR_NO = {"red", "elf_eyes", "elf_hair", "rare_eyes", "rare_hair"}  # traits that one has or has not
TRAITS = SHAPE + OTHER

# Height and weight: SRD, "Random Height and Weight". Inches and pounds;
# the weight is the base + the height's throw x the throw for the weight. mass:
# the usual weight for height (body mass index). ageing: how much age shows.
# point: how pointed the ears are (engine/portrait.py TYPES).
RACES = {
    "human": {"height": {"male": 58, "female": 53}, "dice": 10, "weight": {"male": 120, "female": 85}, "weight_dice": (2, 4), "mass": 24.5,
              "ageing": 1.0, "point": 0.0},
    "elf": {"height": {"male": 53, "female": 53}, "dice": 6, "weight": {"male": 85, "female": 80}, "weight_dice": (1, 6), "mass": 22.3,
            "ageing": 0.5, "point": 1.0},
    "half-elf": {"height": {"male": 55, "female": 53}, "dice": 8, "weight": {"male": 100, "female": 80}, "weight_dice": (2, 4), "mass": 24.0,
                 "ageing": 0.8, "point": 0.42},
    "dwarf": {"height": {"male": 45, "female": 43}, "dice": 4, "weight": {"male": 130, "female": 100}, "weight_dice": (2, 6), "mass": {"male": 46.4, "female": 41.2},
              "ageing": 1.0, "point": 0.0, "frame": (12, 10, -10)},
    "gnome": {"height": {"male": 36, "female": 34}, "dice": 4, "weight": {"male": 40, "female": 35}, "weight_dice": (1, 1), "mass": {"male": 18.8, "female": 18.5},
              "ageing": 1.0, "point": 1.0, "frame": (-24, -5, -5)},
    "halfling": {"height": {"male": 32, "female": 30}, "dice": 4, "weight": {"male": 30, "female": 25}, "weight_dice": (1, 1), "mass": {"male": 18.0, "female": 17.2},
                 "ageing": 0.9, "point": 0.6, "frame": (-22, -4, -4)},
    "half-orc": {"height": {"male": 58, "female": 53}, "dice": 12, "weight": {"male": 150, "female": 110}, "weight_dice": (2, 6), "mass": {"male": 33.6, "female": 32.4},
                 "ageing": 1.0, "point": 0.9, "frame": (14, 9, -8)},
}
ELVEN = {"elf": 1.0, "half-elf": 0.42}  # how far elven hair and dress go
HALF = {"half-elf": ("human", "elf"), "half-orc": ("human", "orc")}

# Light to dark; the words name the tone in between.
SKIN = ("#f2d6c1", "#ebc5a6", "#deae88", "#cb976c", "#b27e54", "#936240", "#744a30", "#573724")
SKIN_WORDS = ("pale", "fair", "light", "tan", "light brown", "brown", "dark brown", "very dark")
HAIR = (("#dcc38f", "light blond"), ("#c09a5c", "blond"), ("#93683b", "light brown"), ("#6b452a", "brown"), ("#4b3123", "dark brown"),
        ("#2d2320", "black"))
RED_HAIR = (("#c9743a", "light red"), ("#a84a20", "red"), ("#7a3519", "auburn"))
LIGHT_EYES = (("#6d8fa6", "blue"), ("#5a7f9c", "blue"), ("#8a969b", "grey"), ("#69845a", "green"))
DARK_EYES = (("#7d6a3c", "hazel"), ("#6a4526", "brown"), ("#3f281a", "dark brown"))

# Only with elven blood: one value is enough for the eyes, the hair takes both.
ELF_EYES = (("#b07f22", "amber"), ("#93a3ae", "silver"), ("#3f8a58", "bright green"), ("#6f5a96", "violet"), ("#3b7fb3", "bright blue"))
ELF_HAIR = (("#e6dfca", "white-gold"), ("#c9ced2", "silver"), ("#d9b25f", "golden"), ("#b4622c", "copper"), ("#222736", "blue-black"))

# Seldom seen colours of the other races. One value is enough for the eyes, the
# hair takes both, as with the elven ones.
RARE_EYES = {"dwarf": (("#a9761f", "amber"), ("#5d6c76", "steel grey")), "gnome": (("#2f8f95", "turquoise"), ("#3f8a58", "bright green"), ("#7a62a3", "violet")),
             "halfling": (("#a07a2a", "golden brown"), ("#3f8a58", "bright green")), "half-orc": (("#b8912b", "yellow"), ("#8e3a24", "reddish brown"))}
RARE_HAIR = {"dwarf": (("#b5441c", "fiery red"), ("#7d8388", "steel grey")), "gnome": (("#ece5d4", "white-blond"), ("#b4622c", "copper")),
             "halfling": (("#8a3f1f", "chestnut"), ("#d9b25f", "golden"))}

MARTIAL = {"fighter", "barbarian", "paladin", "ranger", "warrior"}

# --- Palettes ---------------------------------------------------------------------------------
# Every race's colours, each a list of [colour, word]: what the rules data
# holds (rules.Race.palette, edited by the superadmin) and, without it, the
# tables above. Skin runs from light to dark, hair from light to dark, light
# and dark eyes as found. "special" are the elven colours for elves and
# half-elves (they need elven blood, which humans may carry too: those take
# the elves' palette), and the rare colours for the other races.
PALETTE_KEYS = ("skin", "hair", "red_hair", "light_eyes", "dark_eyes", "special_eyes", "special_hair")
PALETTE_MINIMUM = {"skin": 2, "hair": 1, "red_hair": 1, "light_eyes": 1, "dark_eyes": 1, "special_eyes": 0, "special_hair": 0}
PALETTE_MAXIMUM = 16
ELVEN_RACES = ("elf", "half-elf")
_COLOUR = __import__("re").compile(r"^#[0-9a-fA-F]{6}$")


def default_palette(race):
    """The built-in colours of a race."""
    elven = race in ELVEN_RACES
    rows = {"skin": list(zip(SKIN, SKIN_WORDS)), "hair": HAIR, "red_hair": RED_HAIR, "light_eyes": LIGHT_EYES, "dark_eyes": DARK_EYES,
            "special_eyes": ELF_EYES if elven else RARE_EYES.get(race, ()), "special_hair": ELF_HAIR if elven else RARE_HAIR.get(race, ())}
    return {key: [[colour, word] for colour, word in rows[key]] for key in PALETTE_KEYS}


def clean_palette(value, race):
    """(palette, errors): a stored or edited palette checked; what is missing
    or wrong takes the built-in colours. Empty (no palette) is the built-in
    one without errors."""
    default, errors = default_palette(race), []
    if not value:
        return default, errors
    if not isinstance(value, dict):
        return default, ["The palette must be an object with the lists " + ", ".join(PALETTE_KEYS) + "."]
    out = {}
    for key in PALETTE_KEYS:
        rows = value.get(key, default[key])
        good = isinstance(rows, list) and len(rows) <= PALETTE_MAXIMUM and all(
            isinstance(row, (list, tuple)) and len(row) == 2 and isinstance(row[0], str) and _COLOUR.match(row[0])
            and isinstance(row[1], str) and 0 < len(row[1].strip()) <= 30 for row in rows)
        if not good or len(rows) < PALETTE_MINIMUM[key]:
            errors.append(f"{key}: at least {PALETTE_MINIMUM[key]} and at most {PALETTE_MAXIMUM} entries of [\"#rrggbb\", \"word\"]"
                          " (a word of up to 30 letters).")
            rows = default[key]
        out[key] = [[colour.lower(), word.strip()] for colour, word in rows]
    unknown = sorted(set(value) - set(PALETTE_KEYS))
    if unknown:
        errors.append("Unknown lists: " + ", ".join(unknown) + ".")
    return out, errors


def palette_for(person, race):
    """The palette of a race as the person's facts give it (person["palettes"]:
    {race: palette}, from the rules), else the built-in one."""
    return clean_palette((person.get("palettes") or {}).get(race), race)[0]

# What a disease shows on the face while it lasts, after the SRD's descriptions
# where they give any (project decisions, docs/generator-design.md, "Looks and
# portraits"). Diseases of one's own show what goes with how they are caught.
SIGNS = {"blinding-sickness": ("pallor", "rings", "clouded"), "cackle-fever": ("flush", "sweat"),
         "demon-fever": ("flush", "sweat", "veins", "rings"), "devil-chills": ("pallor", "blue_lips", "rings"),
         "filth-fever": ("flush", "sweat", "pustules"), "mindfire": ("burning", "bloodshot", "sweat"), "mummy-rot": ("ashen", "sunken", "cracks"),
         "red-ache": ("flush", "rash"), "shakes": ("pallor", "rings", "sweat"), "slimy-doom": ("pallor", "sores")}
SIGNS_BY_INFECTION = {"contact": ("flush", "pustules"), "injury": ("flush", "sweat", "pustules"),
                      "inhaled": ("flush", "sweat", "rings"), "ingested": ("pallor", "rings")}
SICK = {"ill": 0.65, "helpless": 1.0}  # how strongly the signs show, by the state of the illness
SCARRING = {"pustules", "sores"}  # signs that leave pockmarks on those who recover
ARMOUR = armours.STYLES
DIRTY = {"farming", "labour", "animal", "wilderness"}
SMITHS = ("smith", "founder", "armorer", "farrier", "charcoal", "kiln", "chimney", "coal")
APRONS = ("bak", "cook", "butcher", "brew", "innkeep", "tavern", "cobbler", "cooper", "potter", "dyer", "tann", "carpenter", "mason")
LEATHER = ("cobbler", "tann", "cooper", "butcher", "carpenter", "mason")
PLAIN = ("#6b5a3c", "#57534a", "#7a6546", "#5d4c37", "#6f6a55", "#4d4a3c")       # undyed wool, bark and earth
DYED = ("#4f6146", "#7a4a34", "#44586b", "#80602f", "#6a3f3a", "#5b5873")        # common dyes
RICH_DYES = ("#5b1f2a", "#27406b", "#2f5044", "#4b3163", "#7a2420", "#2c2a33")   # deep, dear ones
ELF_DYES = ("#3f5a44", "#586a58", "#6c7058", "#3d5561", "#7b8087", "#5a4a66")     # leaf, moss, water, stone
UNBLEACHED = ("#b9ad90", "#c4b896", "#a89b7c", "#b3a68c")                          # undyed linen
FURS = ("#5d4630", "#7a5c3c", "#4a4440", "#8a7a62")
TINKERS = ("clock", "engineer", "mechanic", "lens", "optician", "spectacle", "lock", "alchemist", "glass", "smith", "gem", "jewel", "instrument", "toymaker", "engrav", "wandmaker")
TRIMS = ("#c79d3d", "#b8a06a", "#a9adb0")


def clamp(value, low=-1.0, high=1.0):
    return max(low, min(high, value))


# Where the faces of elves lie: (mean, spread) of a trait.
ELF_MEANS = {"face_width": (-0.35, 0.45), "jaw": (-0.45, 0.45), "chin": (-0.35, 0.45), "cheekbones": (0.5, 0.45), "eye_size": (0.35, 0.45), "eye_tilt": (0.6, 0.45),
             "brows": (-0.45, 0.45), "brow_arch": (0.5, 0.45), "nose_width": (-0.45, 0.45), "nose_bridge": (-0.3, 0.45), "ears": (0.1, 0.6)}


# The same for the others: "tone" as a beta distribution, "red" the chance of a
# red value, "rare" those of a rare one for eyes and hair. Orcs only count as
# the other half of half-orcs.
KIN = {
    "dwarf": {"tone": (2.2, 2.4), "red": 0.30, "rare": (0.07, 0.32), "means": {
        "hair": (0.62, 0.24), "eyes": (0.62, 0.22), "curl": (0.46, 0.2), "face_width": (0.7, 0.4), "jaw": (0.4, 0.4), "chin": (0.3, 0.4), "brows": (0.7, 0.4), "forehead": (-0.3, 0.5),
        "nose_width": (0.5, 0.45), "nose_length": (0.3, 0.5), "nose_bridge": (0.4, 0.45), "eye_size": (-0.2, 0.5), "ears": (0.2, 0.5)}},
    "gnome": {"tone": (2.0, 2.0), "red": 0.15, "rare": (0.10, 0.40), "means": {
        "hair": (0.12, 0.2), "eyes": (0.22, 0.2), "curl": (0.4, 0.2), "nose_length": (0.6, 0.45), "nose_width": (0.3, 0.45), "ears": (0.4, 0.5), "eye_size": (0.6, 0.4),
        "cheekbones": (0.4, 0.45), "mouth_width": (0.3, 0.5), "brow_arch": (0.4, 0.5), "face_length": (-0.2, 0.5)}},
    "halfling": {"tone": (1.8, 2.1), "red": 0.10, "rare": (0.07, 0.32), "means": {
        "hair": (0.74, 0.22), "eyes": (0.72, 0.22), "curl": (0.62, 0.18), "warm": (0.6, 0.4), "eye_size": (0.4, 0.45), "face_length": (-0.4, 0.45), "chin": (-0.3, 0.45),
        "nose_width": (0.1, 0.45), "mouth_curve": (0.4, 0.5), "ears": (0.1, 0.5)}},
    "orc": {"tone": (2.0, 1.8), "red": 0.0, "rare": (0.30, 0.0), "means": {
        "hair": (1.0, 0.08), "eyes": (0.72, 0.2), "curl": (0.36, 0.14), "jaw": (0.9, 0.35), "chin": (0.7, 0.4), "brows": (0.9, 0.4), "brow_height": (-0.8, 0.4), "brow_arch": (-0.6, 0.4),
        "forehead": (-0.9, 0.4), "nose_width": (0.8, 0.4), "nose_bridge": (0.7, 0.4), "eye_size": (-0.5, 0.4), "mouth_width": (0.8, 0.4), "cheekbones": (0.6, 0.4), "lips": (0.1, 0.4),
        "face_length": (0.3, 0.45)}},
}


# --- Inheritance ------------------------------------------------------------------------------

def _founder(rng, race="human"):
    """The two values of every trait of someone whose parents are unknown.
    Hair, eyes and curls go with the skin, but loosely. A half-elf has one
    value from a human and one from an elf, a half-orc one from an orc."""
    if race in HALF:
        sides = [_founder(rng, side) for side in HALF[race]]
        return {trait: tuple(_passed(rng, trait, side[trait]) for side in sides) for trait in TRAITS}
    elf, kin = race == "elf", KIN.get(race)
    if kin:
        tone = rng.betavariate(*kin["tone"])
    else:
        tone = rng.betavariate(1.2, 1.9) if elf else rng.betavariate(1.5, 1.9)
    means = {"tone": (tone, 0.06), "hair": (0.28 + 0.8 * tone, 0.17), "eyes": (0.08 + 1.05 * tone, 0.24), "curl": (0.16 + 0.55 * tone, 0.2),
             "eye_fold": (-0.55, 0.45), "lips": (0.7 * (tone - 0.45), 0.45), "nose_width": (0.6 * (tone - 0.45), 0.45),
             "red": (0, 0), "height": (0, 1.2), "eye_hue": (0.5, 0.35), "warm": (0, 0.6)}
    if elf:
        means.update(ELF_MEANS, hair=(0.25 + 0.75 * tone, 0.22), curl=(0.14 + 0.3 * tone, 0.16))
    if kin:
        means.update(kin["means"])
    genes = {}
    for trait in TRAITS:
        if trait in SPECIAL:
            continue  # below, after "red": the dice of humans stay as they were
        mean, spread = means.get(trait, (0, 0.6))
        genes[trait] = (rng.gauss(mean, spread), rng.gauss(mean, spread))
    genes["red"] = tuple(float(rng.random() < (kin["red"] if kin else 0.24) * max(0.0, 1 - 1.4 * tone)) for _k in range(2))
    genes["elf_eyes"] = tuple(float(rng.random() < 0.35) for _k in range(2)) if elf else (0.0, 0.0)
    genes["elf_hair"] = tuple(float(rng.random() < 0.42) for _k in range(2)) if elf else (0.0, 0.0)
    for trait, chance in zip(("rare_eyes", "rare_hair"), kin["rare"] if kin else (0, 0)):
        genes[trait] = tuple(float(rng.random() < chance) for _k in range(2)) if chance else (0.0, 0.0)
    genes["cast"] = (rng.gauss(0.75, 0.2), rng.gauss(0.75, 0.2)) if race == "orc" else (0.0, 0.0)
    return genes


def _passed(rng, trait, values):
    """What a parent passes on: one of its two values, hardly changed. Skin
    tone is many small traits together, so it is passed on mixed."""
    if trait in ("rare_eyes", "rare_hair", "cast") and not any(values):
        return 0.0
    if trait in YES_OR_NO:
        return values[rng.random() < 0.5]
    if trait == "tone":
        share = 0.2 + 0.6 * rng.random()
        return values[0] * share + values[1] * (1 - share) + rng.gauss(0, 0.02)
    return values[rng.random() < 0.5] + rng.gauss(0, 0.04)


def genes_of(seed, index, parents, known=None, races=None):
    """{trait: (value from the mother, value from the father)}. parents:
    {index: (mother's index or None, father's or None)}, at least of the
    person's ancestors. races: {index: race}, human if it is not there."""
    known = {} if known is None else known
    if index in known:
        return known[index]
    rng = make_rng(seed, "looks", index)
    mother, father = parents.get(index, (None, None))
    if mother is None and father is None:
        known[index] = _founder(rng, _race_of(index, races))
        return known[index]
    sides = [genes_of(seed, parent, parents, known, races) if parent is not None else _founder(rng, _race_of(index, races)) for parent in (mother, father)]
    known[index] = {trait: tuple(_passed(rng, trait, side[trait]) for side in sides) for trait in TRAITS}
    return known[index]


def _race_of(index, races):
    race = (races or {}).get(index)
    return race if race in RACES else "human"


def _founder_types(rng, tone, race="human"):
    """Two types of every part; broad and flat noses are more common with dark
    skin, narrow ones with light, as with the width of the nose."""
    weights = {"nose": [4, 2, 2, 0.6 + 4 * tone, 0.3 + 2.5 * tone, 2.6 - 2 * tone], "head": [4, 2.5, 2, 2, 2, 0], "ears": [4, 3, 2, 1.5, 1.5],
               "eyes": [4, 2, 2, 2, 1.5, 0], "mouth": [3, 2, 2, 2], "pointed": [3, 3, 3, 1.5]}
    elven = {**weights, "head": [2.5, 0.3, 0.3, 2.5, 2, 4], "nose": [4, 1.2, 1.5, 0.3 + tone, 0.2 + tone, 4], "eyes": [3, 1.2, 0.8, 1.5, 0.3, 5], "mouth": [3, 3, 1, 2]}
    kin = {"human": weights, "elf": elven,
           "dwarf": {**weights, "head": [1, 2, 3, 0.3, 0.3, 0, 6], "nose": [1, 2, 0.5, 2.5, 1, 0, 4], "eyes": [3, 1, 2, 2, 1.5, 0, 3]},
           "gnome": {**weights, "head": [2, 2, 0, 3, 0.5, 1, 0, 5], "nose": [1, 3, 1.5, 0.5, 0, 2, 4], "eyes": [1, 3, 0.5, 0, 1, 1, 0, 5], "mouth": [2, 3, 3, 1], "pointed": [1, 1, 1, 1, 6]},
           "halfling": {**weights, "head": [2, 4, 0.5, 2, 0, 0, 0, 5], "nose": [2, 0.5, 5, 0.6 + tone, 0.3 + tone, 1, 2], "eyes": [3, 3, 1, 0, 1, 0, 0, 3], "pointed": [0, 0, 0, 0, 0, 1]},
           "orc": {**weights, "head": [0, 0, 2, 0, 0.5, 0, 1, 0, 7], "nose": [0, 0.5, 0, 2, 2.5, 0, 0, 6], "eyes": [1, 0, 2, 3, 0.5, 0, 5], "mouth": [0.5, 0, 2, 0.5, 6], "pointed": [0, 0, 0, 0, 0, 1],
                   "ears": [4, 2, 1, 3, 0.5]}}
    # One of a half-elf's two types is human, the other elven.
    chosen = tuple(_filled(kin[side]) for side in HALF.get(race, (race, race)))
    if race not in HALF:
        return {part: tuple(rng.choices(list(types), chosen[0][part], k=2)) for part, types in TYPES.items()}
    return {part: tuple(rng.choices(list(types), side[part])[0] for side in chosen) for part, types in TYPES.items()}


def _filled(weights):
    """The weights of the types that are not named are 0."""
    return {part: weights[part] + [0] * (len(types) - len(weights[part])) for part, types in TYPES.items()}


def types_of(seed, index, parents, genes, types=None, races=None):
    """{part: (type from the mother, type from the father)} for head, nose,
    eyes, mouth and ears. genes: genes_of has been here (its `known`)."""
    types = {} if types is None else types
    if index in types:
        return types[index]
    rng = make_rng(seed, "types", index)
    tone = clamp(sum(genes_of(seed, index, parents, genes, races)["tone"]) / 2, 0, 1)
    mother, father = parents.get(index, (None, None))
    if mother is None and father is None:
        types[index] = _founder_types(rng, tone, _race_of(index, races))
    else:
        sides = [types_of(seed, parent, parents, genes, types, races) if parent is not None else _founder_types(rng, tone, _race_of(index, races)) for parent in (mother, father)]
        types[index] = {part: tuple(side[part][rng.random() < 0.5] for side in sides) for part in TYPES}
    return types[index]


def shown_types(seed, index, both):
    """{part: (type shown, the other, share of the first)}."""
    rng = make_rng(seed, "types shown", index)
    found = {}
    for part, (one, other) in both.items():
        one, other = (one, other) if rng.random() < 0.5 else (other, one)
        found[part] = (one, other, 0.75 + 0.25 * rng.random())
    return found


def shown(seed, index, genes):
    """{trait: value}: how the two values come out in this person."""
    rng = make_rng(seed, "looks shown", index)
    values = {}
    for trait, (one, other) in genes.items():
        lean = 0.5 + (0.28 if trait == "tone" else 0.42) * (rng.random() * 2 - 1)
        values[trait] = one * lean + other * (1 - lean)
    one, other = genes["eyes"]
    values["eyes"] = 0.75 * max(one, other) + 0.25 * min(one, other)  # dark eyes prevail
    for trait in YES_OR_NO:
        values[trait] = sum(genes[trait])                             # red hair takes both
    return values


# --- The body ---------------------------------------------------------------------------------

def _share_below(value):
    """The normal distribution's share below a value of spread 1."""
    import math
    return 0.5 * (1 + math.erf(value / math.sqrt(2)))


def _two_dice(share, sides=10):
    """The sum of 2d10 (or others) that so large a share of throws stays below."""
    total = 0
    for value in range(2, 2 * sides + 1):
        total += sides - abs(value - sides - 1)
        if share * sides ** 2 < total:
            return value
    return 2 * sides


def age_share(years, ages):
    """0 for a young adult, 0.3 at middle age, 0.65 when old, 1 when venerable
    and beyond. ages: the race's (adult, middle, old, venerable)."""
    marks = list(zip(ages, (0.0, 0.3, 0.65, 1.0)))
    for (y1, s1), (y2, s2) in zip(marks, marks[1:]):
        if years < y2:
            return max(0.0, s1 + (s2 - s1) * (years - y1) / max(1, y2 - y1))
    return 1.0


def _ramp(colours, share):
    """A colour between those of a list."""
    at = clamp(share, 0, 1) * (len(colours) - 1)
    i = min(int(at), len(colours) - 2)
    return mix(colours[i], colours[i + 1], at - i)


def _nearest(rows, share):
    return rows[min(len(rows) - 1, int(clamp(share, 0, 0.999) * len(rows)))]


def feet(inches):
    return f"{inches // 12}'{inches % 12}\""


def looks(seed, index, person, parents, known=None, races=None):
    """The looks of a person, for describe() and engine/portrait.portrait.
    person: {"race", "sex", "age", "ages" (the race's), "str", "class",
    "level", "category" and "profession" (slugs or None), "wealth", "items"
    (slugs owned), "office" (bool), "livery" (optional: {"arms", "rank"} of a member of the watch, or {"arms", "office"} of an office holder, engine/livery.py and engine/regalia.py), "deity" ({"slug", "name"} or None), "perform" (the subject of the best Perform
    skill, "string", "wind", ..., or None), "illness" (optional: {"disease": the rules'
    slug or None, "infection", "state": "incubating", "ill", "helpless" or
    "recovered"}, from the outbreak that is real now)}. races: {index: race}
    of the ancestors. None if the race has no looks yet."""
    race = RACES.get(person["race"])
    if race is None:
        return None
    known = {} if known is None else known
    races = {**(races or {}), index: person["race"]}
    value = shown(seed, index, genes_of(seed, index, parents, known, races))
    types = shown_types(seed, index, types_of(seed, index, parents, known, None, races))
    rng = make_rng(seed, "looks now", index)
    male = person["sex"] == "male"
    age = age_share(person["age"], person["ages"])
    wealth = 0 if person["wealth"] < POOR else 1 if person["wealth"] < 300 else 2 if person["wealth"] < RICH / 2 else 3
    labour = person["category"] in DIRTY

    extra = _two_dice(_share_below(value["height"]), race["dice"])
    inches = race["height"][person["sex"]] + extra
    pounds = race["weight"][person["sex"]] + extra * sum(rng.randint(1, race["weight_dice"][1]) for _k in range(race["weight_dice"][0]))
    mass, usual = pounds * 703 / inches ** 2, race["mass"]
    kin = make_rng(seed, "kin", index)  # for what the other races have of their own
    if isinstance(usual, dict):
        # The weight of the small races hardly differs, so their build does by itself.
        mass, usual = mass + kin.gauss(0, 0.8 if race["weight_dice"][1] > 1 else 3.0), usual[person["sex"]]
    muscle = clamp((person["str"] - 11) / 6)
    full = clamp((mass - usual - 2 * max(0, muscle)) / 6.5 + 0.12 * (wealth - 1) - 0.15 * labour)

    palette, elven_palette = palette_for(person, person["race"]), palette_for(person, "elf")
    tone = clamp(value["tone"], 0, 1)
    skin = _ramp([colour for colour, _word in palette["skin"]], tone + (0.05 if labour else 0))
    sickness = sickness_of(person.get("illness"))
    if sickness and "pallor" in sickness["signs"]:  # the word for the skin stays: it is their own
        skin = mix(skin, "#d8d6cc", 0.28 * sickness["strength"])
    if sickness and "ashen" in sickness["signs"]:  # dry, grey-brown, like old parchment
        skin = mix(skin, "#9c9080", 0.45 * sickness["strength"])
    skin_word = _nearest([word for _colour, word in palette["skin"]], tone)
    if person["race"] == "half-orc":  # grey or greenish
        green, cast = value["warm"] > -0.15, clamp(value["cast"], 0.30, 0.85)
        skin = mix(skin, mix("#7f8f62", "#4d5a38", tone) if green else mix("#8f908a", "#55544f", tone), cast)
        skin_word = ("greenish " if green else "greyish ") + skin_word if cast < 0.5 else ("dark " if tone > 0.6 else "pale " if tone < 0.25 else "") + ("grey-green" if green else "grey")
    skin = mix(skin, "#c9705a" if value["warm"] > 0 else "#b59a5a", 0.10 * min(1, abs(value["warm"])))
    red = value["red"] >= 2
    if red:
        base, hair_word = _nearest(palette["red_hair"], value["hair"])
    else:
        hair_word = _nearest(palette["hair"], value["hair"])[1]
        base = _ramp([colour for colour, _word in palette["hair"]], value["hair"]) if len(palette["hair"]) > 1 else palette["hair"][0][0]
    if value["elf_hair"] >= 2 and elven_palette["special_hair"]:
        red, (base, hair_word) = False, _nearest(elven_palette["special_hair"], value["hair"])
    if value["rare_hair"] >= 2 and person["race"] not in ELVEN_RACES and palette["special_hair"]:
        red, (base, hair_word) = False, _nearest(palette["special_hair"], value["eye_hue"])
    elven = ELVEN.get(person["race"], 0)
    shows = age * race["ageing"]  # elves grow old with few lines and late grey
    grey = clamp((shows - 0.34 - 0.2 * clamp(value["grey"])) / 0.42, 0, 1)
    bald = clamp(0.9 * value["bald"] + 1.1 * age - 0.35, 0, 1) if male and elven < 1 else 0.0
    eye, eye_word = (_nearest(palette["light_eyes"], value["eye_hue"]) if value["eyes"] < 0.40
                     else _nearest(palette["dark_eyes"], (value["eyes"] - 0.40) / 0.45))
    if value["elf_eyes"] and elven_palette["special_eyes"]:
        eye, eye_word = _nearest(elven_palette["special_eyes"], value["eye_hue"])
    if value["rare_eyes"] and person["race"] not in ELVEN_RACES and palette["special_eyes"]:
        eye, eye_word = _nearest(palette["special_eyes"], value["eye_hue"])
    curly = value["curl"] > 0.56

    outfit = _clothes(rng, person, wealth, male)
    if outfit["style"] in ARMOUR:  # its leather, metal and cloth
        kit = make_rng(seed, "armour", index)
        outfit["leather"], outfit["metal"] = kit.choice(armours.LEATHERS), kit.choice(armours.SCALES)
        if outfit["style"] in ("padded", "hide"):
            outfit["colour"] = kit.choice(armours.QUILTS if outfit["style"] == "padded" else armours.HIDES)
    hairstyle = _hairstyle(rng, male, age, bald, curly, wealth, person)
    beard = _beard(rng, value["beard"], age, person) if male and elven < 1 else ""
    headgear, headgear_colour = _headgear(rng, male, age, wealth, person, outfit)
    jewels = make_rng(seed, "jewels", index)
    if elven:
        hairstyle = _elven_hair(jewels, male, age, curly, hairstyle, elven)
        outfit = _elven_clothes(jewels, outfit, wealth, elven)
        if elven == 1 and headgear in ("hat", "straw", "cap") and jewels.random() < 0.6:
            headgear, headgear_colour = "", ""
        if not headgear and outfit["style"] not in ARMOUR and jewels.random() < 0.3 * elven:
            headgear, headgear_colour = ("circlet", "") if wealth >= 2 else ("headband", jewels.choice(ELF_DYES + DYED))
    circlet = None
    if headgear == "circlet":
        circlet = {"kind": jewels.choices(("circlet", "twisted", "diadem", "leaves"), (3, 2, 1.5 if wealth == 3 and not male else 0, 0.5 + 5 * elven))[0],
                   "metal": "gold" if jewels.random() < 0.65 - 0.4 * elven else "silver",
                   "stone": jewels.choice(("ruby", "sapphire", "emerald", "amethyst", "moonstone"))}
    cut = outfit["style"]  # jewellery goes by the first choice
    grown = not male and person["age"] >= 18
    outfit = _everyday(make_rng(seed, "cut", index), outfit, wealth, male, age, grown, person)
    if usual is not race["mass"]:
        hairstyle, beard, headgear, headgear_colour, outfit = _kin_style(kin, person, male, age, wealth, curly, value, hairstyle, beard, headgear, headgear_colour, outfit)
    gear, quiver = slung(make_rng(seed, "slung", index), person["items"], person.get("perform"))
    tusks = round(clamp(0.2 + value["cast"] + kin.uniform(-0.15, 0.15), 0.25, 1), 2) if person["race"] == "half-orc" else 0
    if person["race"] == "half-orc":  # not the long ears a human carries unseen
        types["pointed"] = ("short", "short", 1)
    office = (person.get("livery") or {}).get("office")
    if office and office["kind"] in ("mantle", "gown", "judge") and outfit.get("cloak"):  # worn instead of a cloak
        outfit = {**outfit, "cloak": None}
    return {
        "bust": round(clamp(0.6 + 0.3 * full + 0.2 * value["height"], 0.35, 1), 2) if grown else 0, "tusks": tusks, "frame": race.get("frame"),
        "seed": make_rng(seed, "portrait of", index).randrange(10 ** 8), "sex": person["sex"], "race": person["race"], "age": shows, "point": race["point"],
        "inches": inches, "pounds": pounds, "fullness": full, "muscle": muscle,
        "skin": skin, "skin_word": skin_word,
        "hair": {"primary": base, "secondary": mix(base, "#d9a860" if not red else "#e8954f", 0.28), "accent": mix(base, "#f0d9a8", 0.45)},
        "hair_word": hair_word, "grey": grey, "bald": bald, "curly": curly, "hairstyle": hairstyle, "beard": beard,
        "eyes": eye, "eye_word": eye_word, "types": types, "shape": {trait: clamp((0.85 if trait == "jaw" else 1.2) * value[trait]) for trait in SHAPE},
        "clothes": outfit, "slung": gear, "quiver": quiver, "headgear": headgear, "headgear_colour": headgear_colour, "circlet": circlet,
        "accessories": choose(jewels, male, wealth, person, cut, elven),
        "marks": _marks(make_rng(seed, "marks", index), value, tone, red, wealth, labour, person) + _pockmarks(person.get("illness")),
        "sickness": sickness, "livery": person.get("livery")}


def signs_of(illness):
    """What the disease of an illness shows: SIGNS for the rules' diseases,
    else by how it is caught."""
    return SIGNS.get(illness.get("disease") or "", SIGNS_BY_INFECTION.get(illness.get("infection"), ("flush", "sweat")))


def sickness_of(illness):
    """{"signs", "strength", "bedridden"} while someone is ill, else None."""
    if not illness or illness.get("state") not in SICK:
        return None
    return {"signs": list(signs_of(illness)), "strength": SICK[illness["state"]], "bedridden": illness["state"] == "helpless"}


def _pockmarks(illness):
    return ["pockmarks"] if illness and illness.get("state") == "recovered" and SCARRING & set(signs_of(illness)) else []


# --- Hair and beard ----------------------------------------------------------------------------

def _hairstyle(rng, male, age, bald, curly, wealth, person):
    if male:
        if bald > 0.72:
            return "crown" if age > 0.35 and rng.random() < 0.75 else "bald"
        if person["class"] == "monk" and rng.random() < 0.6:
            return "bald"
        if curly:
            return rng.choices(["curly", "curls"], [5, 1 - bald])[0]
        styles = ["crop", "tousled", "swept", "parted", "shoulder", "tail", "topknot", "bowl", "long"]
        full = 1 - bald
        weights = [5 if person["class"] in MARTIAL else 3, 3 * (1 - age), 3, 2.5, 2 * full, 1.5, 1, (1.5 if wealth < 2 else 0.4) * full, 1 * full]
        return rng.choices(styles, weights)[0]
    if age > 0.62:
        return rng.choices(["bun", "curly" if curly else "bob", "braid"], [6, 2, 1])[0]
    if curly:
        return rng.choices(["curls", "curly", "bun"], [5, 2, 2])[0]
    return rng.choices(["long", "waves", "braid", "bun", "half_up", "bob", "fringe", "two_braids", "shoulder", "crop"],
                       [3, 4, 3, 3, 2 + wealth, 1.5, 2, 3 * (1 - age) if wealth < 3 else 0, 1.5, 0.6])[0]


def _elven_hair(rng, male, age, curly, style, point):
    """Mostly long; a half-elf may as well wear it like a human."""
    if style in ("bald", "crown") or rng.random() > 0.35 + 0.55 * point:
        return style
    if curly:
        return rng.choice(("curls", "waves"))
    styles = {"loose_back": 4, "temple_braids": 3, "half_up": 2, "long": 2, "waves": 0.5 if male else 2, "braid": 1.5, "tail": 2 if male else 0.5,
              "shoulder": 1.5, "tousled": 1 if male else 0, "bun": 0 if male else 1 + 2 * age}
    return rng.choices(list(styles), list(styles.values()))[0]


def _beard(rng, value, age, person):
    if value < -0.75 or person["class"] == "monk":
        return ""
    if age < 0.05:  # only just grown up
        return "stubble" if value > 0 and rng.random() < 0.4 else ""
    styles = ["", "stubble", "short", "full", "long", "goatee", "moustache"]
    weights = [4, 3 * (1 - age), 3, 2 + 2 * age, 3 * max(0, age - 0.45) * (3 if person["class"] in ("wizard", "cleric", "druid") else 1), 1.2, 1.2]
    if value < -0.2:
        weights[2:5] = [1, 0, 0]
    return rng.choices(styles, weights)[0]


# --- What they wear ----------------------------------------------------------------------------

def _clothes(rng, person, wealth, male):
    """{"style", "colour", "second", "wealth", "cloak"}: armour and outfits
    they own first, else by profession and wealth."""
    items, category = person["items"], person["category"]
    colours = (PLAIN, PLAIN + DYED, DYED + RICH_DYES[:3], RICH_DYES)[wealth]
    colour, second = rng.choice(colours), rng.choice(TRIMS if wealth >= 2 else PLAIN + DYED)
    cloak = ""
    armour = armours.worn(items)
    if armour:  # always worn (the user's wish); the draw that once let 20% go without stays, so the rest stays the same
        rng.random()
        style, colour = armour, rng.choice(RICH_DYES)
        cloak = rng.choice(RICH_DYES) if rng.random() < 0.35 else ""
    elif category in ("religious", "magical") or "monks-outfit" in items or person["class"] in ("cleric", "wizard", "druid", "sorcerer", "adept"):
        style = "robe"
    elif {"nobles-outfit", "royal-outfit", "courtiers-outfit"} & items or wealth == 3 or (wealth == 2 and category in ("learned", "trade", "civic")):
        style = "doublet" if male else "gown"
    elif "scholars-outfit" in items:
        style = "robe"
    elif not male and rng.random() < 0.45:
        style = "gown"
    else:
        style = rng.choices(["shirt", "tunic"], [5 if male else 2, 4])[0]
    apron = ""
    profession = person["profession"] or ""
    if style in ("shirt", "tunic") or (style == "gown" and wealth < 2):
        if (any(word in profession for word in APRONS) or category == "craft") and rng.random() < 0.5:
            style, apron = "apron", "#6e4a2c" if any(word in profession for word in SMITHS + LEATHER) else rng.choice(("#cfc5ad", "#b9ad90"))
        elif style == "tunic" and (category in DIRTY or wealth == 0) and rng.random() < 0.3:
            style = "cowl"
    if not cloak and {"explorers-outfit", "travelers-outfit"} & items and rng.random() < 0.3 and style in ("shirt", "tunic"):
        cloak = rng.choice(PLAIN + DYED)
    return {"style": style, "colour": colour, "second": second, "wealth": wealth, "cloak": cloak, "apron": apron}


def _everyday(rng, outfit, wealth, male, age, grown, person):
    """Other cuts of the everyday clothes and gowns, patterns, patches and
    kerchiefs. grown: a woman of 18 or more; only they wear low necklines."""
    style, rich = outfit["style"], wealth >= 2
    if style in ("shirt", "tunic") or style == "gown" and not rich:
        if male:
            cuts = {"tunic": 2, "shirt": 2, "smock": 2, "band_tunic": 2.2, "laced_shirt": 2, "vest": 2.2}
        else:
            cuts = {"tunic": 0.7, "shirt": 0.5, "smock": 1.6, "band_tunic": 1.5, "laced_shirt": 0.8, "vest": 0.7, "gown": 1.5, "kirtle": 4.5 * (1 - 0.6 * min(1, age)), "shawl": 0.8 + 3.5 * age}
        outfit = {**outfit, "style": rng.choices(list(cuts), list(cuts.values()))[0]}
    elif style == "gown" and rng.random() < 0.6 * (1 - 0.5 * min(1, age)):
        outfit = {**outfit, "style": "low_gown"}
    style = outfit["style"]
    if style in ("smock", "laced_shirt") and not rich and rng.random() < 0.5:
        outfit["colour"] = rng.choice(UNBLEACHED)
    if style in ("kirtle", "laced_shirt", "low_gown"):
        often = 0.7 if person["category"] == "performance" else 0.2 if person["category"] in ("religious", "healing") else 0.5
        outfit["low"] = grown and rng.random() < often * (1 - 0.5 * min(1, age)) + (0.2 if style == "low_gown" else 0)
    if style in ("tunic", "band_tunic", "smock", "vest", "kirtle") and rng.random() < 0.3:
        outfit["pattern"] = rng.choice(("stripes", "checks"))
    if style in ("tunic", "band_tunic", "smock", "laced_shirt") and rng.random() < (0.35, 0.08, 0, 0)[wealth]:
        outfit["patch"] = rng.choice((-1, 1))
    if style in ("tunic", "smock", "vest", "shirt") and not rich and rng.random() < 0.22:
        outfit["kerchief"] = rng.choice(DYED)
    return outfit


# Clothes that another race's own dress can take the place of.
PLAIN_CUTS = ("tunic", "shirt", "smock", "band_tunic", "laced_shirt", "vest")


def _pick(rng, **chances):
    return rng.choices(list(chances), list(chances.values()))[0]


def _kin_style(rng, person, male, age, wealth, curly, value, hairstyle, beard, headgear, colour, outfit):
    """Hair, beards and dress that dwarves, gnomes, halflings and half-orcs
    often wear."""
    race, hairy = person["race"], hairstyle not in ("bald", "crown")
    plain, martial = outfit["style"] in PLAIN_CUTS, person["class"] in MARTIAL or person["category"] == "martial"
    young, job = age < 0.05, person["profession"] or ""
    armed = outfit["style"] in ARMOUR
    if race == "dwarf":
        if male:  # dwarven women have no beards (a project decision)
            beard = _pick(rng, short=4, full=3) if young else _pick(rng, short=0.6, full=3, long=3 + 4 * age, braided=3, braids=2.2, forked=2.2)
            if hairy and rng.random() < 0.5:
                hairstyle = _pick(rng, tail=2, swept=2, topknot=1, long=2, curls=1 + 2 * curly)
        elif hairy and rng.random() < 0.65:
            hairstyle = _pick(rng, two_braids=4 * (1 - 0.6 * min(1, age)), crown_braid=3.5, braid=2, bun=1)
        if plain and rng.random() < 0.3:
            outfit = {**outfit, "style": "fur", "fur": rng.choice(FURS), "kerchief": ""}
        if armed and rng.random() < 0.45 or martial and not headgear and rng.random() < 0.15:
            headgear, colour = "helmet", rng.choice(("#96683a", "#b8923f", "#5f666c"))
    elif race == "gnome":
        if male:
            beard = "" if young or value["beard"] < -0.6 else _pick(rng, pointed=4, goatee=3, short=2, moustache=2, full=1)
        if hairy and not curly and rng.random() < (0.5 if male else 0.2):
            hairstyle = "wild"
        elif hairy and not male and rng.random() < 0.4:
            hairstyle = _pick(rng, two_braids=3, bun=2, crown_braid=1)
        if plain and rng.random() < 0.5:
            outfit = {**outfit, "style": "vest"}
        if not armed and not headgear:
            if any(word in job for word in TINKERS) and rng.random() < 0.6:
                headgear, colour = "goggles", "#5a3a26"
            elif outfit["style"] != "robe" and rng.random() < 0.2:
                headgear, colour = "pointed_cap", rng.choice(DYED)
    elif race == "halfling":
        beard = "sideburns" if male and not young and value["beard"] > -0.5 else ""
        if hairy and not male and rng.random() < 0.3:
            hairstyle = "crown_braid"
        if plain and rng.random() < 0.5:
            outfit = {**outfit, "style": "vest"}
            if not outfit.get("kerchief") and wealth < 2 and rng.random() < 0.3:
                outfit["kerchief"] = rng.choice(DYED)
    elif race == "half-orc":
        if hairy and rng.random() < 0.55:
            hairstyle = _pick(rng, shaved=4, locks=2, topknot=2, crop=2) if male else _pick(rng, locks=3, braid=2, tail=2, shaved=1.2, two_braids=1)
        if plain and rng.random() < 0.3:
            outfit = {**outfit, "style": "fur", "fur": rng.choice(FURS), "kerchief": ""}
    return hairstyle, beard, headgear, colour, outfit


def _elven_clothes(rng, outfit, wealth, point):
    """Elven cuts and colours instead of some of the usual ones."""
    if outfit["style"] in (*ARMOUR, "apron"):
        return outfit if not outfit["cloak"] else {**outfit, "clasp": "leaf"}
    outfit = {**outfit, "clasp": "leaf"}
    if rng.random() < 0.65 * point:
        outfit["colour"] = rng.choice(ELF_DYES)
    if rng.random() < 0.6 * point:
        fine = outfit["style"] in ("doublet", "gown", "robe") and wealth >= 2
        outfit["style"] = "high_collar" if fine and rng.random() < 0.6 else "wrap"
        outfit["second"] = rng.choice(TRIMS if wealth >= 2 else ELF_DYES + ("#b8a06a",))
    if not outfit["cloak"] and outfit["style"] in ("wrap", "tunic", "shirt") and rng.random() < 0.15 * point:
        outfit["cloak"] = rng.choice(ELF_DYES)
    return outfit


def _headgear(rng, male, age, wealth, person, outfit):
    if outfit["style"] in (*ARMOUR, "robe"):
        return "", ""
    if not male:
        if wealth == 3 and rng.random() < 0.3:
            return "circlet", ""
        if wealth < 2 and rng.random() < 0.18 + 0.3 * age:
            return rng.choice(("coif", "scarf")), rng.choice(("#d8cdb4", "#cfc3a6") if rng.random() < 0.5 else DYED)
    if outfit["style"] in ("shirt", "tunic", "apron", "cowl", "gown"):
        outdoors = person["category"] in DIRTY
        if person["category"] == "farming" and rng.random() < 0.2:
            return "straw", rng.choice(DYED)
        if rng.random() < (0.28 if outdoors else 0.14) * (1 if male else 0.2):
            return rng.choices(("hat", "cap", "hood"), (3, 3, 1.5 if outdoors and outfit["style"] != "cowl" else 0))[0], rng.choice(PLAIN + DYED)
    return "", ""


def _marks(rng, value, tone, red, wealth, labour, person):
    found = []
    if tone < 0.42 and value["freckles"] > (0.1 if red else 0.5):
        found.append("freckles")
    if person["class"] in MARTIAL or person["category"] == "martial":
        if rng.random() < min(0.75, 0.12 + 0.11 * person["level"]):
            found.append(rng.choice(("scar_cheek", "scar_brow", "scar_lip")))
    elif rng.random() < 0.03:
        found.append(rng.choice(("scar_cheek", "scar_brow", "scar_lip")))
    profession = person["profession"] or ""
    if any(word in profession for word in SMITHS) and rng.random() < 0.7:
        found.append("soot")
    elif rng.random() < (0.35 if labour else 0) + (0.25 if wealth == 0 else 0):
        found.append("dirt")
    return found


# --- In words -----------------------------------------------------------------------------------

BUILDS = (("gaunt", "thin", "sinewy"), ("slim", "lean", "athletic"), ("average", "average", "broad-shouldered"),
          ("plump", "heavy", "burly"), ("very fat", "fat", "massive"))
STYLES = {
    "crop": "cut short", "wild": "standing up in all directions", "shaved": "shaved at the sides", "locks": "in long twisted locks",
    "crown_braid": "in a braid round the head", "tousled": "short and untidy", "swept": "combed back", "shoulder": "shoulder-length", "tail": "tied back",
    "curly": "short and curly", "curls": "long and curly", "long": "long and straight", "waves": "long and wavy", "bob": "chin-length",
    "parted": "short with a side parting", "topknot": "tied in a knot on top", "bowl": "cut in a bowl shape", "fringe": "long with a fringe",
    "two_braids": "in two braids", "half_up": "long and tied back at the top", "temple_braids": "long with a thin braid at each temple", "loose_back": "long and combed back", "braid": "in a braid", "bun": "in a bun"}
BEARDS = {"stubble": "stubble", "short": "a short beard", "full": "a full beard", "long": "a long beard", "goatee": "a goatee",
          "moustache": "a moustache", "pointed": "a pointed beard", "braided": "a long braided beard", "braids": "a beard in two braids",
          "forked": "a forked beard with a ring on each end", "sideburns": "long sideburns"}
FEATURES = (
    ("nose_length", 0.75, "a long nose", "a short nose"), ("nose_width", 0.75, "a broad nose", "a narrow nose"),
    ("nose_bend", 0.8, "a crooked nose", None), ("jaw", 0.55, "a square jaw", "a narrow jaw"), ("cheekbones", 0.75, "high cheekbones", None),
    ("lips", 0.75, "full lips", "thin lips"), ("brows", 0.75, "heavy eyebrows", "thin eyebrows"), ("ears", 0.8, "large ears", "small ears"),
    ("eye_spacing", 0.85, "wide-set eyes", "close-set eyes"), ("face_length", 0.8, "a long face", "a short face"), ("eye_size", 0.85, "large eyes", "small eyes"),
    ("chin", 0.8, "a broad chin", "a pointed chin"))
TYPE_WORDS = {
    "head": {"round": "a round face", "square": "a square face", "heart": "a heart-shaped face", "long": "a long face", "angular": "an angular face", "broad": "a broad, heavy face", "small": "a small, round face", "heavy-jawed": "a heavy jaw"},
    "nose": {"straight": "a straight nose", "hooked": "a hooked nose", "snub": "a snub nose", "broad": "a broad nose", "flat": "a flat nose", "narrow": "a narrow nose", "bulbous": "a bulbous nose", "upturned": "a wide, upturned nose"},
    "eyes": {"slanted": "slanted eyes", "round": "round eyes", "hooded": "hooded eyes", "narrow": "narrow eyes", "downturned": "downturned eyes", "deep-set": "deep-set eyes", "big": "very large eyes"},
    "mouth": {"curved": "a strongly curved upper lip", "wide": "a wide mouth", "full": "a full lower lip", "heavy": "a heavy lower lip"},
    "ears": {"standing out": "ears that stand out", "long-lobed": "long earlobes"}}
# The part a feature belongs to: at most one is named of each.
PARTS = {"nose_length": "nose", "nose_width": "nose", "nose_bend": "nose", "jaw": "head", "cheekbones": "cheeks", "lips": "mouth", "brows": "brows", "ears": "ears",
         "eye_spacing": "eyes", "eye_size": "eyes", "face_length": "head", "chin": "head"}
MARKS = {"freckles": "freckles", "pockmarks": "pockmarks from an illness", "scar_cheek": "a scar on the cheek", "scar_brow": "a scar through one eyebrow", "scar_lip": "a scar across the lips"}
SIGN_WORDS = {"ashen": "ashen and withered", "burning": "with a burning red brow", "bloodshot": "with bloodshot eyes",
              "sunken": "with sunken cheeks", "pallor": "pale and grey", "flush": "flushed with fever", "sweat": "sweating", "rings": "with dark rings under the eyes",
              "clouded": "with clouded eyes", "blue_lips": "with blue lips", "veins": "with dark veins at the temples",
              "pustules": "with pustules on the face", "rash": "with a red rash", "sores": "with weeping sores", "cracks": "with dry, cracking skin"}
GARMENTS = {"smock": "a linen smock", "band_tunic": "a tunic with a wide border", "laced_shirt": "a laced linen shirt", "vest": "a buttoned vest over a shirt", "shawl": "a woollen shawl over a dress",
            "kirtle": "a laced kirtle over a linen shift", "low_gown": "a gown with a wide neckline", "fur": "a tunic with a fur collar", "tunic": "a laced tunic", "shirt": "an open jerkin over a shirt", "doublet": "a buttoned doublet", "gown": "a gown", "apron": "an apron over a shirt", "wrap": "a wrapped tunic with embroidered edges", "high_collar": "a robe with a high open collar", "cowl": "a tunic with a hood", "robe": "a robe",
            **armours.WORDS}
HEADGEAR = {"hat": "a felt hat", "straw": "a straw hat", "cap": "a soft wool cap", "hood": "a wool hood", "coif": "a linen cap", "scarf": "a headscarf", "headband": "a headband", "helmet": "a steel helmet", "goggles": "goggles on the forehead",
            "pointed_cap": "a pointed felt cap"}
# Elves and half-elves: named in every description.
POINTED = {"upright": "long upright ears", "swept": "long ears swept back", "leaf-shaped": "long leaf-shaped ears", "sideways": "long ears that stand out to the sides", "broad": "large pointed ears", "short": "small pointed ears"}


def _circlet_words(circlet):
    metal, kind = circlet["metal"], circlet["kind"]
    return {"twisted": f"a twisted {metal} circlet", "diadem": f"a {metal} diadem set with {circlet['stone']}", "leaves": f"a {metal} circlet of leaves"}.get(kind, f"a {metal} circlet")


def _join(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def build_word(found):
    row = 0 if found["fullness"] < -0.6 else 1 if found["fullness"] < -0.2 else 2 if found["fullness"] < 0.35 else 3 if found["fullness"] < 0.8 else 4
    return BUILDS[row][0 if found["muscle"] < -0.2 else 2 if found["muscle"] > 0.45 else 1]


def hair_word(found):
    """The colour alone: "brown", "grey", "bald"."""
    if found["hairstyle"] == "bald":
        return "bald"
    return "white" if found["grey"] > 0.92 else "grey" if found["grey"] > 0.6 else found["hair_word"]


def hair_text(found):
    """"grey hair in a bun", "brown hair going grey, cut short", "bald"."""
    if found["hairstyle"] == "bald":
        return "no hair"
    word = hair_word(found) + " hair" + (" going grey" if 0.12 < found["grey"] <= 0.6 else "")
    if found["hairstyle"] == "crown":
        return f"{word} around a bald crown"
    thin = " and thinning" if found["bald"] > 0.4 else ""
    style = STYLES[found["hairstyle"]]
    return f"{word}{'' if style.startswith('in a') else ','} {style}{thin}"


def describe(found, name, male):
    """A short paragraph about the looks, plain sentences."""
    he, his = ("He", "His") if male else ("She", "Her")
    build = build_word(found)
    race = RACES[found["race"]]
    # Against the average of the race and sex; 2d10 spread more than 2d6.
    height = (found["inches"] - race["height"]["male" if male else "female"] - race["dice"] - 1) * 10 / race["dice"]
    tall = "very tall" if height >= 7 else "tall" if height >= 4 else "very short" if height <= -7 else "short" if height <= -4 else "of average height"
    if tall != "of average height" and found["race"] != "human":
        tall += f" for {'an' if found['race'] == 'elf' else 'a'} {found['race']}"
    body = "of average height and build" if tall == "of average height" and build == "average" else f"{tall} and {'of average build' if build == 'average' else build}"
    text = [f"{name} is {body}, with {found['skin_word']} skin, {found['eye_word']} eyes and {hair_text(found)}."]
    kinds = {part: TYPE_WORDS.get(part, {}).get(choice[0]) for part, choice in found["types"].items()}
    marked = [(part, kinds[part]) for part in ("head", "nose")]
    for trait, limit, high, low in sorted(FEATURES, key=lambda row: -abs(found["shape"][row[0]]) / row[1]):
        value = found["shape"][trait]
        marked.append((PARTS[trait], high if value >= limit else low if value <= -limit else None))
    marked += [(part, kinds[part]) for part in ("ears", "eyes", "mouth")]
    features = {}
    for part, word in marked:
        if word and part not in features and len(features) < 3:
            features[part] = word
    if found["point"]:
        features["ears"] = POINTED[found["types"]["pointed"][0]] if found["race"] != "half-elf" else "slightly pointed ears"
    more = list(features.values()) + ([BEARDS[found["beard"]]] if found["beard"] else []) + [MARKS[m] for m in found["marks"] if m in MARKS]
    if found["tusks"]:
        more.insert(0, "large tusks" if found["tusks"] > 0.7 else "small tusks")
    if more:
        text.append(f"{he} has {_join(more)}.")
    worn = [GARMENTS[found["clothes"]["style"]]] + (["a kerchief"] if found["clothes"].get("kerchief") else []) + (["a cloak"] if found["clothes"]["cloak"] else [])
    if found["headgear"]:
        worn.append(_circlet_words(found["circlet"]) if found["headgear"] == "circlet" else HEADGEAR[found["headgear"]])
    worn += [words(item) for item in found["accessories"]]
    if livery_words(found.get("livery")):
        worn.append(livery_words(found["livery"]))
    text.append(f"{he} wears {_join(worn)}.")
    if found.get("slung"):
        carried = [WEAPON_WORDS[item["kind"]] for item in found["slung"]] + (["a quiver of arrows"] if found.get("quiver") else [])
        text.append(f"{he} carries {_join(carried)} over {his.lower()} shoulder{'s' if len(carried) > 1 else ''}.")
    sickness = found.get("sickness")
    if sickness:
        signs = [SIGN_WORDS[sign] for sign in sickness["signs"] if sign in SIGN_WORDS]
        plain, having = [w for w in signs if not w.startswith("with ")], [w[len("with "):] for w in signs if w.startswith("with ")]
        said = ", ".join(part for part in (_join(plain) if plain else "", f"with {_join(having)}" if having else "") if part)
        text.append(f"{he} {'lies ill in bed' if sickness['bedridden'] else 'looks ill'}: {said}.")
    if "soot" in found["marks"]:
        text.append(f"There is soot on {his.lower()} face from work.")
    elif "dirt" in found["marks"]:
        text.append(f"{his} face is often dirty.")
    return " ".join(text)

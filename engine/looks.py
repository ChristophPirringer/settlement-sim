"""What people look like: height, weight, colours, face, hair, age, clothes and
marks. Pure Python, no Django; see docs/generator-design.md, "Looks and
portraits". Nothing is stored: all of it follows from the seed, the person's
number, their ancestors and what they own and do.

Every inherited trait has two values, one from each parent. A child gets one
of the two values of its mother and one of its father's, and shows a mixture
of both that may lean to either side. Those whose parents are unknown draw
theirs at random.

Humans, elves and half-elves so far (RACES): other races have no looks yet.
"""
from .character_description import POOR, RICH
from .drawing import mix
from .jewellery import choose, words
from .portrait import TYPES
from .rng import make_rng

# The shape of the face, each -1 to 1 (engine/portrait.py Face).
SHAPE = ("face_width", "face_length", "jaw", "chin", "cheekbones", "forehead", "eye_size", "eye_tilt", "eye_spacing", "eye_fold",
         "brows", "brow_arch", "brow_height", "nose_width", "nose_length", "nose_bridge", "nose_bend", "mouth_width",
         "mouth_curve", "lips", "ears")
OTHER = ("height", "grey", "bald", "beard", "freckles", "hair", "red", "curl", "eyes", "eye_hue", "tone", "warm", "elf_eyes", "elf_hair")
YES_OR_NO = {"red", "elf_eyes", "elf_hair"}  # traits that one has or has not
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
}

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

MARTIAL = {"fighter", "barbarian", "paladin", "ranger", "warrior"}
ARMOURED = {"full-plate": "plate", "half-plate": "plate", "breastplate": "plate", "banded-mail": "plate", "splint-mail": "plate",
            "chainmail": "mail", "chain-shirt": "mail", "scale-mail": "mail"}
DIRTY = {"farming", "labour", "animal", "wilderness"}
SMITHS = ("smith", "founder", "armorer", "farrier", "charcoal", "kiln", "chimney", "coal")
APRONS = ("bak", "cook", "butcher", "brew", "innkeep", "tavern", "cobbler", "cooper", "potter", "dyer", "tann", "carpenter", "mason")
LEATHER = ("cobbler", "tann", "cooper", "butcher", "carpenter", "mason")
PLAIN = ("#6b5a3c", "#57534a", "#7a6546", "#5d4c37", "#6f6a55", "#4d4a3c")       # undyed wool, bark and earth
DYED = ("#4f6146", "#7a4a34", "#44586b", "#80602f", "#6a3f3a", "#5b5873")        # common dyes
RICH_DYES = ("#5b1f2a", "#27406b", "#2f5044", "#4b3163", "#7a2420", "#2c2a33")   # deep, dear ones
ELF_DYES = ("#3f5a44", "#586a58", "#6c7058", "#3d5561", "#7b8087", "#5a4a66")     # leaf, moss, water, stone
TRIMS = ("#c79d3d", "#b8a06a", "#a9adb0")


def clamp(value, low=-1.0, high=1.0):
    return max(low, min(high, value))


# Where the faces of elves lie: (mean, spread) of a trait.
ELF_MEANS = {"face_width": (-0.35, 0.45), "jaw": (-0.45, 0.45), "chin": (-0.35, 0.45), "cheekbones": (0.5, 0.45), "eye_size": (0.35, 0.45), "eye_tilt": (0.6, 0.45),
             "brows": (-0.45, 0.45), "brow_arch": (0.5, 0.45), "nose_width": (-0.45, 0.45), "nose_bridge": (-0.3, 0.45), "ears": (0.1, 0.6)}


# --- Inheritance ------------------------------------------------------------------------------

def _founder(rng, race="human"):
    """The two values of every trait of someone whose parents are unknown.
    Hair, eyes and curls go with the skin, but loosely. A half-elf has one
    value from a human and one from an elf."""
    if race == "half-elf":
        sides = [_founder(rng, "human"), _founder(rng, "elf")]
        return {trait: tuple(_passed(rng, trait, side[trait]) for side in sides) for trait in TRAITS}
    elf = race == "elf"
    tone = rng.betavariate(1.2, 1.9) if elf else rng.betavariate(1.5, 1.9)
    means = {"tone": (tone, 0.06), "hair": (0.28 + 0.8 * tone, 0.17), "eyes": (0.08 + 1.05 * tone, 0.24), "curl": (0.16 + 0.55 * tone, 0.2),
             "eye_fold": (-0.55, 0.45), "lips": (0.7 * (tone - 0.45), 0.45), "nose_width": (0.6 * (tone - 0.45), 0.45),
             "red": (0, 0), "height": (0, 1.2), "eye_hue": (0.5, 0.35), "warm": (0, 0.6)}
    if elf:
        means.update(ELF_MEANS, hair=(0.25 + 0.75 * tone, 0.22), curl=(0.14 + 0.3 * tone, 0.16))
    genes = {}
    for trait in TRAITS:
        if trait in ("elf_eyes", "elf_hair"):
            continue  # below, after "red": the dice of humans stay as they were
        mean, spread = means.get(trait, (0, 0.6))
        genes[trait] = (rng.gauss(mean, spread), rng.gauss(mean, spread))
    genes["red"] = tuple(float(rng.random() < 0.24 * max(0.0, 1 - 1.4 * tone)) for _k in range(2))
    genes["elf_eyes"] = tuple(float(rng.random() < 0.35) for _k in range(2)) if elf else (0.0, 0.0)
    genes["elf_hair"] = tuple(float(rng.random() < 0.42) for _k in range(2)) if elf else (0.0, 0.0)
    return genes


def _passed(rng, trait, values):
    """What a parent passes on: one of its two values, hardly changed. Skin
    tone is many small traits together, so it is passed on mixed."""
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
    # One of a half-elf's two types is human, the other elven.
    chosen = {"human": (weights, weights), "elf": (elven, elven), "half-elf": (weights, elven)}[race]
    if chosen[0] is chosen[1]:
        return {part: tuple(rng.choices(list(types), chosen[0][part], k=2)) for part, types in TYPES.items()}
    return {part: tuple(rng.choices(list(types), side[part])[0] for side in chosen) for part, types in TYPES.items()}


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
    (slugs owned), "office" (bool)}. races: {index: race} of the ancestors. None if the race has no looks yet."""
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
    mass = pounds * 703 / inches ** 2
    muscle = clamp((person["str"] - 11) / 6)
    full = clamp((mass - race["mass"] - 2 * max(0, muscle)) / 6.5 + 0.12 * (wealth - 1) - 0.15 * labour)

    tone = clamp(value["tone"], 0, 1)
    skin = _ramp(SKIN, tone + (0.05 if labour else 0))
    skin = mix(skin, "#c9705a" if value["warm"] > 0 else "#b59a5a", 0.10 * min(1, abs(value["warm"])))
    red = value["red"] >= 2
    if red:
        base, hair_word = _nearest(RED_HAIR, value["hair"])
    else:
        hair_word = _nearest(HAIR, value["hair"])[1]
        base = _ramp([colour for colour, _word in HAIR], value["hair"])
    if value["elf_hair"] >= 2:
        red, (base, hair_word) = False, _nearest(ELF_HAIR, value["hair"])
    point = race["point"]
    shows = age * race["ageing"]  # elves grow old with few lines and late grey
    grey = clamp((shows - 0.34 - 0.2 * clamp(value["grey"])) / 0.42, 0, 1)
    bald = clamp(0.9 * value["bald"] + 1.1 * age - 0.35, 0, 1) if male and point < 1 else 0.0
    eye, eye_word = (_nearest(LIGHT_EYES, value["eye_hue"]) if value["eyes"] < 0.40 else _nearest(DARK_EYES, (value["eyes"] - 0.40) / 0.45))
    if value["elf_eyes"]:
        eye, eye_word = _nearest(ELF_EYES, value["eye_hue"])
    curly = value["curl"] > 0.56

    outfit = _clothes(rng, person, wealth, male)
    hairstyle = _hairstyle(rng, male, age, bald, curly, wealth, person)
    beard = _beard(rng, value["beard"], age, person) if male and point < 1 else ""
    headgear, headgear_colour = _headgear(rng, male, age, wealth, person, outfit)
    jewels = make_rng(seed, "jewels", index)
    if point:
        hairstyle = _elven_hair(jewels, male, age, curly, hairstyle, point)
        outfit = _elven_clothes(jewels, outfit, wealth, point)
        if point == 1 and headgear in ("hat", "straw", "cap") and jewels.random() < 0.6:
            headgear, headgear_colour = "", ""
        if not headgear and outfit["style"] not in ("plate", "mail") and jewels.random() < 0.3 * point:
            headgear, headgear_colour = ("circlet", "") if wealth >= 2 else ("headband", jewels.choice(ELF_DYES + DYED))
    circlet = None
    if headgear == "circlet":
        circlet = {"kind": jewels.choices(("circlet", "twisted", "diadem", "leaves"), (3, 2, 1.5 if wealth == 3 and not male else 0, 0.5 + 5 * point))[0],
                   "metal": "gold" if jewels.random() < 0.65 - 0.4 * point else "silver",
                   "stone": jewels.choice(("ruby", "sapphire", "emerald", "amethyst", "moonstone"))}
    return {
        "seed": make_rng(seed, "portrait of", index).randrange(10 ** 8), "sex": person["sex"], "race": person["race"], "age": shows, "point": point,
        "inches": inches, "pounds": pounds, "fullness": full, "muscle": muscle,
        "skin": skin, "skin_word": _nearest(SKIN_WORDS, tone),
        "hair": {"primary": base, "secondary": mix(base, "#d9a860" if not red else "#e8954f", 0.28), "accent": mix(base, "#f0d9a8", 0.45)},
        "hair_word": hair_word, "grey": grey, "bald": bald, "curly": curly, "hairstyle": hairstyle, "beard": beard,
        "eyes": eye, "eye_word": eye_word, "types": types, "shape": {trait: clamp((0.85 if trait == "jaw" else 1.2) * value[trait]) for trait in SHAPE},
        "clothes": outfit, "headgear": headgear, "headgear_colour": headgear_colour, "circlet": circlet,
        "accessories": choose(jewels, male, wealth, person, outfit["style"], point),
        "marks": _marks(make_rng(seed, "marks", index), value, tone, red, wealth, labour, person)}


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
    armour = next((ARMOURED[slug] for slug in items if slug in ARMOURED), None)
    if armour and rng.random() < 0.8:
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


def _elven_clothes(rng, outfit, wealth, point):
    """Elven cuts and colours instead of some of the usual ones."""
    if outfit["style"] in ("plate", "mail", "apron"):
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
    if outfit["style"] in ("plate", "mail", "robe"):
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
    "crop": "cut short", "tousled": "short and untidy", "swept": "combed back", "shoulder": "shoulder-length", "tail": "tied back",
    "curly": "short and curly", "curls": "long and curly", "long": "long and straight", "waves": "long and wavy", "bob": "chin-length",
    "parted": "short with a side parting", "topknot": "tied in a knot on top", "bowl": "cut in a bowl shape", "fringe": "long with a fringe",
    "two_braids": "in two braids", "half_up": "long and tied back at the top", "temple_braids": "long with a thin braid at each temple", "loose_back": "long and combed back", "braid": "in a braid", "bun": "in a bun"}
BEARDS = {"stubble": "stubble", "short": "a short beard", "full": "a full beard", "long": "a long beard", "goatee": "a goatee",
          "moustache": "a moustache"}
FEATURES = (
    ("nose_length", 0.75, "a long nose", "a short nose"), ("nose_width", 0.75, "a broad nose", "a narrow nose"),
    ("nose_bend", 0.8, "a crooked nose", None), ("jaw", 0.55, "a square jaw", "a narrow jaw"), ("cheekbones", 0.75, "high cheekbones", None),
    ("lips", 0.75, "full lips", "thin lips"), ("brows", 0.75, "heavy eyebrows", "thin eyebrows"), ("ears", 0.8, "large ears", "small ears"),
    ("eye_spacing", 0.85, "wide-set eyes", "close-set eyes"), ("face_length", 0.8, "a long face", "a short face"), ("eye_size", 0.85, "large eyes", "small eyes"),
    ("chin", 0.8, "a broad chin", "a pointed chin"))
TYPE_WORDS = {
    "head": {"round": "a round face", "square": "a square face", "heart": "a heart-shaped face", "long": "a long face", "angular": "an angular face"},
    "nose": {"straight": "a straight nose", "hooked": "a hooked nose", "snub": "a snub nose", "broad": "a broad nose", "flat": "a flat nose", "narrow": "a narrow nose"},
    "eyes": {"slanted": "slanted eyes", "round": "round eyes", "hooded": "hooded eyes", "narrow": "narrow eyes", "downturned": "downturned eyes"},
    "mouth": {"curved": "a strongly curved upper lip", "wide": "a wide mouth", "full": "a full lower lip"},
    "ears": {"standing out": "ears that stand out", "long-lobed": "long earlobes"}}
# The part a feature belongs to: at most one is named of each.
PARTS = {"nose_length": "nose", "nose_width": "nose", "nose_bend": "nose", "jaw": "head", "cheekbones": "cheeks", "lips": "mouth", "brows": "brows", "ears": "ears",
         "eye_spacing": "eyes", "eye_size": "eyes", "face_length": "head", "chin": "head"}
MARKS = {"freckles": "freckles", "scar_cheek": "a scar on the cheek", "scar_brow": "a scar through one eyebrow", "scar_lip": "a scar across the lips"}
GARMENTS = {"tunic": "a laced tunic", "shirt": "a shirt and an open jerkin", "doublet": "a buttoned doublet", "gown": "a gown", "apron": "a shirt and an apron", "wrap": "a wrapped tunic with embroidered edges", "high_collar": "a robe with a high open collar", "cowl": "a tunic with a hood", "robe": "a robe",
            "mail": "mail under a surcoat", "plate": "plate armour"}
HEADGEAR = {"hat": "a felt hat", "straw": "a straw hat", "cap": "a soft wool cap", "hood": "a wool hood", "coif": "a linen cap", "scarf": "a headscarf", "headband": "a headband"}
# Elves and half-elves: named in every description.
POINTED = {"upright": "long upright ears", "swept": "long ears swept back", "leaf-shaped": "long leaf-shaped ears", "sideways": "long ears that stand out to the sides"}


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
        tall += {"elf": " for an elf", "half-elf": " for a half-elf"}[found["race"]]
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
        features["ears"] = POINTED[found["types"]["pointed"][0]] if found["point"] == 1 else "slightly pointed ears"
    more = list(features.values()) + ([BEARDS[found["beard"]]] if found["beard"] else []) + [MARKS[m] for m in found["marks"] if m in MARKS]
    if more:
        text.append(f"{he} has {_join(more)}.")
    worn = [GARMENTS[found["clothes"]["style"]]] + (["a cloak"] if found["clothes"]["cloak"] else [])
    if found["headgear"]:
        worn.append(_circlet_words(found["circlet"]) if found["headgear"] == "circlet" else HEADGEAR[found["headgear"]])
    worn += [words(item) for item in found["accessories"]]
    text.append(f"{he} wears {_join(worn)}.")
    if "soot" in found["marks"]:
        text.append(f"There is soot on {his.lower()} face from work.")
    elif "dirt" in found["marks"]:
        text.append(f"{his} face is often dirty.")
    return " ".join(text)

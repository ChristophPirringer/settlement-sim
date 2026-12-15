"""What people look like: height, weight, colours, face, hair, age, clothes and
marks. Pure Python, no Django; see docs/generator-design.md, "Looks and
portraits". Nothing is stored: all of it follows from the seed, the person's
number, their ancestors and what they own and do.

Every inherited trait has two values, one from each parent. A child gets one
of the two values of its mother and one of its father's, and shows a mixture
of both that may lean to either side. Those whose parents are unknown draw
theirs at random.

Only humans so far (RACES): other races have no looks yet.
"""
from .character_description import POOR, RICH
from .portrait import TYPES, mix
from .rng import make_rng

# The shape of the face, each -1 to 1 (engine/portrait.py Face).
SHAPE = ("face_width", "face_length", "jaw", "chin", "cheekbones", "forehead", "eye_size", "eye_tilt", "eye_spacing", "eye_fold",
         "brows", "brow_arch", "brow_height", "nose_width", "nose_length", "nose_bridge", "nose_bend", "mouth_width",
         "mouth_curve", "lips", "ears")
OTHER = ("height", "grey", "bald", "beard", "freckles", "hair", "red", "curl", "eyes", "eye_hue", "tone", "warm")
TRAITS = SHAPE + OTHER

# Height and weight: SRD, "Random Height and Weight". Inches and pounds;
# the weight is the base + the height's 2d10 x 2d4.
RACES = {
    "human": {"height": {"male": 58, "female": 53}, "weight": {"male": 120, "female": 85}},
}

# Light to dark; the words name the tone in between.
SKIN = ("#f2d6c1", "#ebc5a6", "#deae88", "#cb976c", "#b27e54", "#936240", "#744a30", "#573724")
SKIN_WORDS = ("pale", "fair", "light", "tan", "light brown", "brown", "dark brown", "very dark")
HAIR = (("#dcc38f", "light blond"), ("#c09a5c", "blond"), ("#93683b", "light brown"), ("#6b452a", "brown"), ("#4b3123", "dark brown"),
        ("#2d2320", "black"))
RED_HAIR = (("#c9743a", "light red"), ("#a84a20", "red"), ("#7a3519", "auburn"))
LIGHT_EYES = (("#6d8fa6", "blue"), ("#5a7f9c", "blue"), ("#8a969b", "grey"), ("#69845a", "green"))
DARK_EYES = (("#7d6a3c", "hazel"), ("#6a4526", "brown"), ("#3f281a", "dark brown"))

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
TRIMS = ("#c79d3d", "#b8a06a", "#a9adb0")


def clamp(value, low=-1.0, high=1.0):
    return max(low, min(high, value))


# --- Inheritance ------------------------------------------------------------------------------

def _founder(rng):
    """The two values of every trait of someone whose parents are unknown.
    Hair, eyes and curls go with the skin, but loosely."""
    tone = rng.betavariate(1.5, 1.9)
    means = {"tone": (tone, 0.06), "hair": (0.28 + 0.8 * tone, 0.17), "eyes": (0.08 + 1.05 * tone, 0.24), "curl": (0.16 + 0.55 * tone, 0.2),
             "eye_fold": (-0.55, 0.45), "lips": (0.7 * (tone - 0.45), 0.45), "nose_width": (0.6 * (tone - 0.45), 0.45),
             "red": (0, 0), "height": (0, 1.2), "eye_hue": (0.5, 0.35), "warm": (0, 0.6)}
    genes = {}
    for trait in TRAITS:
        mean, spread = means.get(trait, (0, 0.6))
        genes[trait] = (rng.gauss(mean, spread), rng.gauss(mean, spread))
    genes["red"] = tuple(float(rng.random() < 0.24 * max(0.0, 1 - 1.4 * tone)) for _k in range(2))
    return genes


def _passed(rng, trait, values):
    """What a parent passes on: one of its two values, hardly changed. Skin
    tone is many small traits together, so it is passed on mixed."""
    if trait == "red":
        return values[rng.random() < 0.5]
    if trait == "tone":
        share = 0.2 + 0.6 * rng.random()
        return values[0] * share + values[1] * (1 - share) + rng.gauss(0, 0.02)
    return values[rng.random() < 0.5] + rng.gauss(0, 0.04)


def genes_of(seed, index, parents, known=None):
    """{trait: (value from the mother, value from the father)}. parents:
    {index: (mother's index or None, father's or None)}, at least of the
    person's ancestors."""
    known = {} if known is None else known
    if index in known:
        return known[index]
    rng = make_rng(seed, "looks", index)
    mother, father = parents.get(index, (None, None))
    if mother is None and father is None:
        known[index] = _founder(rng)
        return known[index]
    sides = [genes_of(seed, parent, parents, known) if parent is not None else _founder(rng) for parent in (mother, father)]
    known[index] = {trait: tuple(_passed(rng, trait, side[trait]) for side in sides) for trait in TRAITS}
    return known[index]


def _founder_types(rng, tone):
    """Two types of every part; broad and flat noses are more common with dark
    skin, narrow ones with light, as with the width of the nose."""
    weights = {"nose": [4, 2, 2, 0.6 + 4 * tone, 0.3 + 2.5 * tone, 2.6 - 2 * tone], "head": [4, 2.5, 2, 2, 2], "ears": [4, 3, 2, 1.5, 1.5],
               "eyes": [4, 2, 2, 2, 1.5], "mouth": [3, 2, 2, 2]}
    return {part: tuple(rng.choices(list(types), weights[part], k=2)) for part, types in TYPES.items()}


def types_of(seed, index, parents, genes, types=None):
    """{part: (type from the mother, type from the father)} for head, nose,
    eyes, mouth and ears. genes: genes_of has been here (its `known`)."""
    types = {} if types is None else types
    if index in types:
        return types[index]
    rng = make_rng(seed, "types", index)
    tone = clamp(sum(genes_of(seed, index, parents, genes)["tone"]) / 2, 0, 1)
    mother, father = parents.get(index, (None, None))
    if mother is None and father is None:
        types[index] = _founder_types(rng, tone)
    else:
        sides = [types_of(seed, parent, parents, genes, types) if parent is not None else _founder_types(rng, tone) for parent in (mother, father)]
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
    values["red"] = genes["red"][0] + genes["red"][1]                 # red hair takes both
    return values


# --- The body ---------------------------------------------------------------------------------

def _share_below(value):
    """The normal distribution's share below a value of spread 1."""
    import math
    return 0.5 * (1 + math.erf(value / math.sqrt(2)))


def _two_d10(share):
    """The sum of 2d10 that so large a share of throws stays below."""
    total = 0
    for value in range(2, 21):
        total += 10 - abs(value - 11)
        if share * 100 < total:
            return value
    return 20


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


def looks(seed, index, person, parents, known=None):
    """The looks of a person, for describe() and engine/portrait.portrait.
    person: {"race", "sex", "age", "ages" (the race's), "str", "class",
    "level", "category" and "profession" (slugs or None), "wealth", "items"
    (slugs owned), "office" (bool)}. None if the race has no looks yet."""
    race = RACES.get(person["race"])
    if race is None:
        return None
    known = {} if known is None else known
    value = shown(seed, index, genes_of(seed, index, parents, known))
    types = shown_types(seed, index, types_of(seed, index, parents, known))
    rng = make_rng(seed, "looks now", index)
    male = person["sex"] == "male"
    age = age_share(person["age"], person["ages"])
    wealth = 0 if person["wealth"] < POOR else 1 if person["wealth"] < 300 else 2 if person["wealth"] < RICH / 2 else 3
    labour = person["category"] in DIRTY

    extra = _two_d10(_share_below(value["height"] / 1.0))
    inches = race["height"][person["sex"]] + extra
    pounds = race["weight"][person["sex"]] + extra * (rng.randint(1, 4) + rng.randint(1, 4))
    mass = pounds * 703 / inches ** 2
    muscle = clamp((person["str"] - 11) / 6)
    full = clamp((mass - 24.5 - 2 * max(0, muscle)) / 6.5 + 0.12 * (wealth - 1) - 0.15 * labour)

    tone = clamp(value["tone"], 0, 1)
    skin = _ramp(SKIN, tone + (0.05 if labour else 0))
    skin = mix(skin, "#c9705a" if value["warm"] > 0 else "#b59a5a", 0.10 * min(1, abs(value["warm"])))
    red = value["red"] >= 2
    if red:
        base, hair_word = _nearest(RED_HAIR, value["hair"])
    else:
        hair_word = _nearest(HAIR, value["hair"])[1]
        base = _ramp([colour for colour, _word in HAIR], value["hair"])
    grey = clamp((age - 0.34 - 0.2 * clamp(value["grey"])) / 0.42, 0, 1)
    bald = clamp(0.9 * value["bald"] + 1.1 * age - 0.35, 0, 1) if male else 0.0
    eye, eye_word = (_nearest(LIGHT_EYES, value["eye_hue"]) if value["eyes"] < 0.40 else _nearest(DARK_EYES, (value["eyes"] - 0.40) / 0.45))
    curly = value["curl"] > 0.56

    outfit = _clothes(rng, person, wealth, male)
    hairstyle = _hairstyle(rng, male, age, bald, curly, wealth, person)
    beard = _beard(rng, value["beard"], age, person) if male else ""
    headgear, headgear_colour = _headgear(rng, male, age, wealth, person, outfit)
    return {
        "seed": make_rng(seed, "portrait of", index).randrange(10 ** 8), "sex": person["sex"], "age": age,
        "inches": inches, "pounds": pounds, "fullness": full, "muscle": muscle,
        "skin": skin, "skin_word": _nearest(SKIN_WORDS, tone),
        "hair": {"primary": base, "secondary": mix(base, "#d9a860" if not red else "#e8954f", 0.28), "accent": mix(base, "#f0d9a8", 0.45)},
        "hair_word": hair_word, "grey": grey, "bald": bald, "curly": curly, "hairstyle": hairstyle, "beard": beard,
        "eyes": eye, "eye_word": eye_word, "types": types, "shape": {trait: clamp((0.85 if trait == "jaw" else 1.2) * value[trait]) for trait in SHAPE},
        "clothes": outfit, "headgear": headgear, "headgear_colour": headgear_colour,
        "accessories": _accessories(rng, male, wealth, person, outfit), "marks": _marks(rng, value, tone, red, wealth, labour, person)}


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


def _accessories(rng, male, wealth, person, outfit):
    found = []
    if {"holy-symbol-silver", "holy-symbol-wooden"} & person["items"] and outfit["style"] not in ("plate", "doublet"):
        found.append("holy")
    elif wealth == 3 and not male and outfit["style"] == "gown":
        found.append(rng.choice(("pearls", "chain")))
    elif person["office"] or (wealth == 3 and rng.random() < 0.5):
        if outfit["style"] in ("doublet", "robe", "gown"):
            found.append("chain")
    if not male and rng.random() < 0.15 + 0.2 * wealth:
        found.append("earrings")
    return found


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
    "two_braids": "in two braids", "half_up": "long and tied back at the top", "braid": "in a braid", "bun": "in a bun"}
BEARDS = {"stubble": "stubble", "short": "a short beard", "full": "a full beard", "long": "a long beard", "goatee": "a goatee",
          "moustache": "a moustache"}
FEATURES = (
    ("nose_length", 0.75, "a long nose", "a short nose"), ("nose_width", 0.75, "a broad nose", "a narrow nose"),
    ("nose_bend", 0.8, "a crooked nose", None), ("jaw", 0.55, "a square jaw", "a narrow jaw"), ("cheekbones", 0.75, "high cheekbones", None),
    ("lips", 0.75, "full lips", "thin lips"), ("brows", 0.75, "heavy eyebrows", "thin eyebrows"), ("ears", 0.8, "large ears", "small ears"),
    ("eye_spacing", 0.85, "wide-set eyes", "close-set eyes"), ("face_length", 0.8, "a long face", "a short face"), ("eye_size", 0.85, "large eyes", "small eyes"),
    ("chin", 0.8, "a broad chin", "a pointed chin"))
TYPE_WORDS = {
    "head": {"round": "a round face", "square": "a square face", "heart": "a heart-shaped face", "long": "a long face"},
    "nose": {"straight": "a straight nose", "hooked": "a hooked nose", "snub": "a snub nose", "broad": "a broad nose", "flat": "a flat nose", "narrow": "a narrow nose"},
    "eyes": {"round": "round eyes", "hooded": "hooded eyes", "narrow": "narrow eyes", "downturned": "downturned eyes"},
    "mouth": {"curved": "a strongly curved upper lip", "wide": "a wide mouth", "full": "a full lower lip"},
    "ears": {"standing out": "ears that stand out", "long-lobed": "long earlobes"}}
# The part a feature belongs to: at most one is named of each.
PARTS = {"nose_length": "nose", "nose_width": "nose", "nose_bend": "nose", "jaw": "head", "cheekbones": "cheeks", "lips": "mouth", "brows": "brows", "ears": "ears",
         "eye_spacing": "eyes", "eye_size": "eyes", "face_length": "head", "chin": "head"}
MARKS = {"freckles": "freckles", "scar_cheek": "a scar on the cheek", "scar_brow": "a scar through one eyebrow", "scar_lip": "a scar across the lips"}
GARMENTS = {"tunic": "a laced tunic", "shirt": "a shirt and an open jerkin", "doublet": "a buttoned doublet", "gown": "a gown", "apron": "a shirt and an apron", "cowl": "a tunic with a hood", "robe": "a robe",
            "mail": "mail under a surcoat", "plate": "plate armour"}
HEADGEAR = {"hat": "a felt hat", "straw": "a straw hat", "cap": "a soft wool cap", "hood": "a wool hood", "coif": "a linen cap", "scarf": "a headscarf", "circlet": "a gold circlet"}
ACCESSORIES = {"holy": "a holy symbol", "pearls": "a string of pearls", "chain": "a gold chain with a pendant", "earrings": "earrings"}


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
    height = found["inches"] - (69 if male else 64)
    tall = "very tall" if height >= 7 else "tall" if height >= 4 else "very short" if height <= -7 else "short" if height <= -4 else "of average height"
    body = "of average height and build" if tall == "of average height" and build == "average" else f"{tall} and {'of average build' if build == 'average' else build}"
    text = [f"{name} is {body}, with {found['skin_word']} skin, {found['eye_word']} eyes and {hair_text(found)}."]
    kinds = {part: TYPE_WORDS[part].get(choice[0]) for part, choice in found["types"].items()}
    marked = [(part, kinds[part]) for part in ("head", "nose")]
    for trait, limit, high, low in sorted(FEATURES, key=lambda row: -abs(found["shape"][row[0]]) / row[1]):
        value = found["shape"][trait]
        marked.append((PARTS[trait], high if value >= limit else low if value <= -limit else None))
    marked += [(part, kinds[part]) for part in ("ears", "eyes", "mouth")]
    features = {}
    for part, word in marked:
        if word and part not in features and len(features) < 3:
            features[part] = word
    more = list(features.values()) + ([BEARDS[found["beard"]]] if found["beard"] else []) + [MARKS[m] for m in found["marks"] if m in MARKS]
    if more:
        text.append(f"{he} has {_join(more)}.")
    worn = [GARMENTS[found["clothes"]["style"]]] + (["a cloak"] if found["clothes"]["cloak"] else [])
    worn += [HEADGEAR[found["headgear"]]] if found["headgear"] else []
    worn += [ACCESSORIES[item] for item in found["accessories"]]
    text.append(f"{he} wears {_join(worn)}.")
    if "soot" in found["marks"]:
        text.append(f"There is soot on {his.lower()} face from work.")
    elif "dirt" in found["marks"]:
        text.append(f"{his} face is often dirty.")
    return " ".join(text)

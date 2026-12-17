"""The signs of a settlement's organized groups (engine/organizations.py).
Pure Python, no Django; see docs/generator-design.md, "Organizations".

Each kind shows itself as such groups did:
  mercenaries  a standard on a pole, like the banners of the free companies
               and the landsknechts: two bold colours, one beast or weapon
               (engine/heraldry.py, drawn as a banner). Members wear the
               company's arms as a badge, its captain a sash in its colours.
  adventurers  a badge, after the livery badges that retainers wore (the white
               hart): one charge on a round field with a metal rim, from the
               party's name or from what its members do. Members pin it on.
  criminals    no arms: a secret mark scratched in chalk where they meet or
               work, as the old signs of thieves and tramps were. Members wear
               nothing that gives them away.
  watch        the town's own arms (engine/livery.py).

Derived like the town's arms, from the seed, the group's number, its name
and its members; renaming the group can change it.
"""
from . import heraldry
from .drawing import f_
from .heraldry_charges import _circle
from .rng import make_rng, weighted_choice

COLOURS = ("gules", "azure", "vert", "sable", "purpure")
METALS = ("or", "argent")

# The name's adjective sets the colour of the charge or the field.
ADJECTIVES = {"Iron": "sable", "Black": "sable", "Red": "gules", "Crimson": "gules", "Bloody": "gules", "Scarlet": "gules",
              "Golden": "or", "Silver": "argent", "White": "argent", "Grey": "argent", "Steel": "azure", "Bright": "or",
              "Midnight": "azure", "Pale": "argent", "Velvet": "purpure"}
# The name's noun sets the charge: (kind, variant or None for any).
MERCENARY_CHARGES = {"Blades": ("sword", 0), "Swords": ("sword", 1), "Shields": ("sword", 2), "Lances": ("spear", 1), "Spears": ("spear", None),
                     "Wolves": ("wolf", None), "Hounds": ("wolf", 1), "Hawks": ("eagle", None), "Ravens": ("martlet", None),
                     "Boars": ("boar", None), "Bears": ("bear", None), "Lions": ("lion", None), "Banners": ("star", None)}
MERCENARY_ANY = {"sword": 3, "spear": 2, "lion": 2, "wolf": 2, "eagle": 1, "boar": 1, "bear": 1}
PARTY_CHARGES = {"Lanterns": ("flame", None), "Torches": ("flame", None), "Stars": ("star", None), "Compass": ("star", None),
                 "Blades": ("sword", 0), "Shields": ("tower", None), "Oaths": ("book", None), "Seekers": ("key", None),
                 "Pathfinders": ("key", None), "Wanderers": ("martlet", None)}
# What a party's members do (engine/organizations.PARTY_ROLES) gives the charge otherwise.
ROLE_CHARGES = {"front": "sword", "healer": "cup", "arcanist": "book", "scout": "key"}

# The criminals' marks, by the name's noun; any of them otherwise.
MARKS = ("hand", "knife", "rat", "hood", "mask", "crow", "lantern", "fingers", "rings", "thorn", "key", "eye")
CRIMINAL_MARKS = {"Hand": "hand", "Glove": "hand", "Knives": "knife", "Rats": "rat", "Cloaks": "hood", "Shadows": "eye",
                  "Masks": "mask", "Crows": "crow", "Lanterns": "lantern", "Fingers": "fingers", "Brotherhood": "rings",
                  "Kin": "rings", "Thorns": "thorn", "Keys": "key"}
CHALK = "#e8e4d8"


def _words(name):
    return [word.strip(".,'") for word in (name or "").split()]


def _from_name(name, table):
    for word in _words(name):
        if word in table:
            return table[word]
    return None


def design(seed, number, kind, name, roles=()):
    """The group's sign: {"form": "banner", "arms"}, {"form": "badge",
    "arms"} or {"form": "mark", "mark", "variant"}; None for the watch.
    roles: what the members of a party do ("front", "healer", ...)."""
    rng = make_rng(seed, "group sign", number)
    if kind == "mercenaries":
        return {"form": "banner", "arms": _company(rng, name)}
    if kind == "adventurers":
        return {"form": "badge", "arms": _party(rng, name, roles)}
    if kind == "criminals":
        mark = _from_name(name, CRIMINAL_MARKS) or MARKS[rng.randrange(len(MARKS))]
        return {"form": "mark", "mark": mark, "variant": rng.randrange(3)}
    return None


def _tinctures(rng, name):
    """(field, charge): one a colour and the other a metal, after the
    name's adjective when it has one."""
    wanted = _from_name(name, ADJECTIVES)
    colour, shiny = COLOURS[rng.randrange(len(COLOURS))], METALS[rng.randrange(2)]
    if wanted in METALS:
        return colour, wanted
    if wanted:
        return shiny, wanted
    return (colour, shiny) if rng.random() < 0.6 else (shiny, colour)


def _charge(rng, name, table, fallback):
    found = _from_name(name, table)
    kind, variant = found if found else (weighted_choice(rng, fallback), None)
    return kind, rng.randrange(heraldry.VARIANTS) if variant is None else variant


def _company(rng, name):
    field, tincture = _tinctures(rng, name)
    kind, variant = _charge(rng, name, MERCENARY_CHARGES, MERCENARY_ANY)
    division = weighted_choice(rng, {"plain": 3, "per_pale": 2, "per_fess": 1.5, "per_bend": 1})
    # A divided field is halved in the two tinctures; the charge is then
    # counterchanged (engine/heraldry.on()), as on the town's arms.
    return heraldry.clean(dict(heraldry.DEFAULTS, shape=weighted_choice(rng, {"heater": 2, "french": 3, "round": 1}), division=division,
                               field=field, field2=tincture, charge=kind, variant=variant, tincture=tincture, count=1))


def _party(rng, name, roles):
    field, tincture = _tinctures(rng, name)
    found = _from_name(name, PARTY_CHARGES)
    if found:
        kind, variant = found[0], rng.randrange(heraldry.VARIANTS) if found[1] is None else found[1]
    else:
        counts = {}
        for role in roles:
            if role in ROLE_CHARGES:
                counts[ROLE_CHARGES[role]] = counts.get(ROLE_CHARGES[role], 0) + 1
        kind = weighted_choice(rng, counts) if counts else ("star", "key", "sword", "flame")[rng.randrange(4)]
        variant = rng.randrange(heraldry.VARIANTS)
    return heraldry.clean(dict(heraldry.DEFAULTS, shape="round", field=field, field2=tincture, charge=kind, variant=variant,
                               tincture=tincture))


# --- Words ----------------------------------------------------------------------------------

WORDS = {"or": "gold", "argent": "silver", "ermine": "ermine", "gules": "red", "azure": "blue", "vert": "green", "sable": "black",
         "purpure": "purple"}
CHARGE_WORDS = {"sword": ("a sword", "two crossed swords", "a battle-axe"), "spear": ("a spear", "a lance with a pennon", "two crossed spears"),
                "wolf": ("a wolf's head", "a hound's head", "a snarling wolf's head"), "lion": ("a lion's face", "a lion's head", "a lion's face"),
                "bear": ("a muzzled bear's head", "a bear's head", "a bear's paw"), "eagle": ("an eagle",) * 3, "martlet": ("a bird",) * 3,
                "boar": ("a boar",) * 3, "star": ("a star",) * 3, "flame": ("a flame",) * 3, "tower": ("a tower",) * 3,
                "book": ("a book",) * 3, "key": ("a key",) * 3, "cup": ("a cup",) * 3}
MARK_WORDS = {"hand": "an open hand", "knife": "a knife", "rat": "a rat", "hood": "a hooded head", "mask": "a mask", "crow": "a crow",
              "lantern": "a lantern", "fingers": "three strokes under a bar", "rings": "two linked rings", "thorn": "a thorn",
              "key": "a key", "eye": "an open eye"}
MARK_EXTRAS = ("", ", struck through", ", in a circle")


def charge_words(arms):
    return CHARGE_WORDS.get(arms["charge"], ("a " + arms["charge"],) * 3)[arms["variant"]]


def words(sign):
    """A sentence about the sign: "A banner of red and gold with a boar.",
    "A badge: a gold key on blue.", "Its mark: a rat in a circle, in chalk."."""
    if not sign:
        return ""
    if sign["form"] == "mark":
        return f"Its mark, scratched in chalk: {MARK_WORDS[sign['mark']]}{MARK_EXTRAS[sign['variant']]}."
    arms = sign["arms"]
    thing = charge_words(arms)
    if sign["form"] == "badge":
        return f"Its badge: {thing} in {WORDS[arms['tincture']]} on {WORDS[arms['field']]}, in a silver rim."
    field = WORDS[arms["field"]] if arms["division"] == "plain" else f"{WORDS[arms['field']]} and {WORDS[arms['field2']]}"
    shape = {"heater": "a standard", "french": "a swallow-tailed standard", "round": "a fringed standard"}[arms["shape"]]
    return f"It rides under {shape} of {field} with {thing}."


# --- Drawing --------------------------------------------------------------------------------

BADGE_SIZE = 200  # the badge's frame, like the shield's


def _badge_on(s, arms, rim="#b4b8bb"):
    """The round badge on a sheet whose units are the shield's (0 to 200)."""
    s.path(_circle(100, 100, 98), fill=rim, stroke=heraldry.INK, width=4)
    s.path(_circle(100, 100, 84), fill=heraldry.TINCTURES[arms["field"]], stroke=heraldry.INK, width=2.4)
    s.path(_circle(100, 100, 91), stroke="#ffffff", width=1.6, opacity=0.5)
    heraldry.charge(s, arms["charge"], arms["variant"], 100, 100, 120, arms["tincture"], arms["field"])


def _mark_on(s, sign):
    """The chalk mark on a sheet, in units of 0 to 200."""
    rng = make_rng(sign["mark"], "chalk", sign["variant"])
    d = MARK_PATHS[sign["mark"]]()
    for k in range(2):  # chalk: two rough passes
        wobble = [rng.uniform(-1.6, 1.6) for _ in range(2)]
        s.path(_shift(d, 100 + wobble[0], 100 + wobble[1]), stroke=CHALK, width=6 - 2.5 * k, opacity=0.85 - 0.25 * k)
    if sign["variant"] == 1:
        s.path(_shift("M-62 56L62 -56", 100, 100), stroke=CHALK, width=5, opacity=0.85)
    if sign["variant"] == 2:
        s.path(_circle(100, 100, 82), stroke=CHALK, width=5, opacity=0.85)


def _shift(d, dx, dy):
    from .heraldry_charges import transform

    return transform(d, dx, dy, 1.0)


def svg(sign, prefix="org"):
    """The sign as a picture on its own."""
    s = heraldry._Sheet(prefix)
    if sign["form"] == "banner":
        return heraldry.svg(sign["arms"], banner=True, prefix=prefix)
    if sign["form"] == "badge":
        _badge_on(s, sign["arms"])
        box = (-8, -8, 216, 216)
    else:  # a patch of dark stone with the mark on it
        s.path("M-4 6L196 -6L206 192L6 204Z", fill="#3e3b38", stroke="#24211f", width=3)
        s.path("M30 20L60 30M150 170L180 160M20 160L36 172", stroke="#56524e", width=2)
        _mark_on(s, sign)
        box = (-12, -12, 224, 224)
    defs = "".join(s.defs)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(f_(v) for v in box)}" fill="none" '
            f'stroke-linecap="round" stroke-linejoin="round"><defs>{defs}</defs>{"".join(s.out)}</svg>')


def draw_worn(sheet, sign, rank, x, y, height, name="group"):
    """What a member wears of the group's sign on a portrait's sheet: the
    company's arms as a shield badge, the party's round badge; nothing of a
    criminal mark. x, y: the middle of its top; height: its height."""
    if not sign or sign["form"] == "mark":
        return
    if sign["form"] == "banner":
        heraldry.badge(sheet, sign["arms"], x, y, height, name=name)
        return
    k = height / BADGE_SIZE
    s = heraldry._Moved(sheet, x - 100 * k, y, k, name)
    _badge_on(s, sign["arms"])


# The marks, in a frame of about -60..60 around 0, 0, drawn as lines.
MARK_PATHS = {
    "hand": lambda: ("M-24 54L-26 10L-40 -12M-26 10L-22 -44M-10 8L-6 -56M4 8L10 -50M16 12L26 -36M22 30L44 -2M-24 54L20 54L24 30"),
    "knife": lambda: "M-44 44L-20 20M-26 14L-14 26M-20 20L40 -40L46 -52L34 -46L-20 20",
    "rat": lambda: ("M-40 10Q-40 -16 -10 -20Q20 -22 30 0L48 6L30 12Q14 26 -14 24Q-36 22 -40 10ZM-40 10Q-60 20 -54 40Q-48 56 -20 50"
                    "M24 -6L22 -16M-2 22L-4 34M14 20L16 32"),
    "hood": lambda: "M-40 50Q-44 -10 -20 -40Q0 -60 20 -40Q44 -10 40 50ZM-18 20Q-20 -16 0 -24Q20 -16 18 20Q0 30 -18 20Z",
    "mask": lambda: "M-54 -6Q-40 -24 0 -10Q40 -24 54 -6Q50 24 20 20Q0 6 -20 20Q-50 24 -54 -6ZM-30 0L-14 0M14 0L30 0",
    "crow": lambda: ("M-46 14Q-30 -10 4 -12Q18 -30 34 -22L52 -18L36 -12Q34 12 8 20Q-20 26 -46 14ZM-46 14L-60 26M-46 14L-60 10"
                     "M2 20L-2 42L-8 46M12 18L12 40L18 44M30 -20L31 -19M-20 6Q0 -4 18 4"),
    "lantern": lambda: "M-20 -30L20 -30L24 40L-24 40ZM-10 -30L-10 -44L10 -44L10 -30M0 -44L0 -56M-20 0L20 0M0 -10Q8 4 0 20Q-8 4 0 -10Z",
    "fingers": lambda: "M-40 -40L40 -40M-24 -40L-24 44M0 -40L0 44M24 -40L24 44",
    "rings": lambda: "M-10 0A26 26 0 1 1 -10 0.1ZM10 0A26 26 0 1 0 10 0.1Z",
    "thorn": lambda: "M-54 30Q0 -10 54 -30M-30 18L-36 -2M-6 6L-4 -16M18 -6L14 -28M-20 14L-12 32M6 2L14 20M30 -12L36 6",
    "key": lambda: "M-30 -30A16 16 0 1 1 -30 -29.9ZM-19 -19L40 40M28 28L40 16M36 36L48 24",
    "eye": lambda: "M-54 0Q0 -44 54 0Q0 44 -54 0ZM0 -16A16 16 0 1 1 0 16A16 16 0 1 1 0 -16ZM0 -6A6 6 0 1 1 0 6A6 6 0 1 1 0 -6Z",
}


"""Familiars of arcane casters (SRD "Familiars", feat Improved Familiar).
Pure Python, no Django.

Who has one: wizards and sorcerers from 1st level and adepts from 2nd can
call a familiar (rules.Familiar). Calling one is optional in the SRD; here
most do (FAMILIAR_CHANCE, a project decision). A wizard or sorcerer with the
Improved Familiar feat always has one, and it is an improved familiar whose
arcane level and alignment fit (one step from the master's on each axis).

Which one: a weighted draw over the familiars the master may have; a
familiar whose boost tags match the settlement's tags counts BOOST times.

Its numbers (SRD familiar rules), built from the creature's stat block and
the master (familiar_block):
- hit points half the master's (rounded down), the master's base attack
  bonus (its natural attacks and grapple change by the difference), each
  base save the better of its own and the master's;
- skills: for each skill either has, the better of its own total and the
  master's ranks plus its own ability modifier (a skill only the master has
  is listed when that gives at least +1);
- natural armor adjustment and Intelligence by the master's class level
  (NATURAL_ARMOR_INT); special abilities by that level (FAMILIAR_ABILITIES);
  spell resistance master level + 5 from 11th;
- an animal familiar is treated as a magical beast ("augmented").
The master gains the familiar's benefit (Familiar.master_effects, on the
character sheet) and Alertness while it is within arm's reach.
"""
from .abilities import modifier
from .rng import weighted_choice
from .skills import SKILL_ABILITIES, base_skill

# The classes that call a familiar, from which class level (SRD; adept: DMG).
MASTER_LEVEL = {"wizard": 1, "sorcerer": 1, "adept": 2}
# Classes whose levels are arcane caster levels for Improved Familiar.
ARCANE = {"wizard", "sorcerer"}
# How many of them have a familiar (PROVISIONAL project decision: it costs
# 100 gp and a day's ritual, which most wizards find worth it).
FAMILIAR_CHANCE = {"wizard": 0.85, "sorcerer": 0.75, "adept": 0.5}
# A familiar whose boost tags match the settlement's tags is this much likelier.
BOOST = 2.0
IMPROVED_FAMILIAR = "improved-familiar"

# Master class level -> (natural armor adjustment, Intelligence) (SRD table).
NATURAL_ARMOR_INT = [(2, 1, 6), (4, 2, 7), (6, 3, 8), (8, 4, 9), (10, 5, 10),
                     (12, 6, 11), (14, 7, 12), (16, 8, 13), (18, 9, 14), (20, 10, 15)]

# (master level, key) of the familiar's special abilities (SRD). Their
# names and texts are in world/sheet.py (FAMILIAR_ABILITY_TEXT), translated.
FAMILIAR_ABILITIES = [
    (1, "alertness"), (1, "improved-evasion"), (1, "share-spells"), (1, "empathic-link"),
    (3, "deliver-touch-spells"), (5, "speak-with-master"), (7, "speak-with-animals"),
    (11, "spell-resistance"), (13, "scry-on-familiar"),
]

SAVE_ABILITY = {"fort": "con", "ref": "dex", "will": "wis"}
_AXES = {"L": 1, "C": -1, "G": 1, "E": -1}


def _axes(code):
    """"LG" -> (1, 1); "N" -> (0, 0); "NE" -> (0, -1)."""
    if code == "N":
        return 0, 0
    return _AXES.get(code[0], 0), _AXES.get(code[1], 0) if len(code) > 1 else 0


def compatible(master, familiar):
    """Whether a familiar's alignment is within one step of the master's on
    each axis (Improved Familiar); familiars without one always are."""
    if not familiar or not master:
        return True
    (law_a, good_a), (law_b, good_b) = _axes(master), _axes(familiar)
    return abs(law_a - law_b) <= 1 and abs(good_a - good_b) <= 1


def can_have_familiar(class_slug, level):
    return level >= MASTER_LEVEL.get(class_slug, 99)


def familiar_master(totals):
    """(class, master level) for a familiar, or None: of a multiclass
    character the familiar class with the most levels, with the levels of all
    familiar classes added up (SRD: they stack for the familiar's abilities).

    totals: {class: class level}."""
    masters = [(slug, levels) for slug, levels in totals.items() if slug in MASTER_LEVEL]
    if not masters:
        return None
    slug = max(masters, key=lambda pair: pair[1])[0]
    level = sum(levels for _, levels in masters)
    return (slug, level) if can_have_familiar(slug, level) else None


def choose_familiar(rng, class_slug, level, alignment, feat_slugs, tags, familiars):
    """The slug of a person's familiar, or None.

    familiars: {slug: {"improved", "arcane_level", "alignment", "weight",
    "boost_tags"}} of the active familiars.
    """
    if not can_have_familiar(class_slug, level):
        return None
    improved = IMPROVED_FAMILIAR in feat_slugs and class_slug in ARCANE
    if not improved and rng.random() >= FAMILIAR_CHANCE.get(class_slug, 0):
        return None
    weights = _weights(familiars, improved, level, alignment, tags)
    if not weights and improved:
        weights = _weights(familiars, False, level, alignment, tags)  # edited rules: none fits
    try:
        return weighted_choice(rng, weights)
    except ValueError:
        return None


def _weights(familiars, improved, level, alignment, tags):
    weights = {}
    for slug, familiar in familiars.items():
        if bool(familiar["improved"]) != improved:
            continue
        if improved and (level < familiar["arcane_level"]
                         or not compatible(alignment, familiar["alignment"])):
            continue
        weight = familiar["weight"]
        if set(familiar.get("boost_tags") or ()) & set(tags):
            weight *= BOOST
        weights[slug] = weight
    return weights


def armor_and_int(master_level):
    for top, armor, intelligence in NATURAL_ARMOR_INT:
        if master_level <= top:
            return armor, intelligence
    return NATURAL_ARMOR_INT[-1][1:]


def _signed(number):
    return f"{number:+d}"


def familiar_block(familiar, master):
    """The familiar's stat block with its master's numbers.

    familiar: the rules.Familiar fields as a dict.
    master:   {"level", "hp", "bab", "saves": {"fort", "ref", "will"} base
               saves, "skills": {name: ranks}}.
    """
    level = master["level"]
    armor, intelligence = armor_and_int(level)
    scores = dict(familiar["abilities"])
    if scores.get("int") is not None:
        scores["int"] = max(scores["int"], intelligence)
    mods = {key: modifier(value) if value is not None else 0 for key, value in scores.items()}
    bab_change = master["bab"] - familiar["bab"]

    saves = []
    for key, label in (("fort", "Fortitude"), ("ref", "Reflex"), ("will", "Will")):
        listed = familiar["saves"].get(key) or 0
        own_base = listed - modifier(familiar["abilities"].get(SAVE_ABILITY[key]) or 10)
        total = listed + max(0, master["saves"][key] - own_base)
        saves.append({"key": key, "label": label, "total": total})

    skills = {}
    own_mod = lambda name: mods.get(SKILL_ABILITIES.get(base_skill(name)), 0)  # noqa: E731
    for name, total in familiar["skills"].items():
        skills[name] = total
    for name, ranks in (master.get("skills") or {}).items():
        ranks = int(ranks)
        if ranks < 1:
            continue
        own = ranks + own_mod(name)
        # A skill only the master has is listed when it gives at least +1.
        if own > skills.get(name, 0):
            skills[name] = own
    skill_rows = [{"name": name, "total": total} for name, total in sorted(skills.items())]

    attacks = [dict(attack, bonus=attack["bonus"] + bab_change) for attack in familiar["attacks"]]
    for attack in attacks:
        attack["bonus_text"] = _signed(attack["bonus"])
        attack["rollable"] = "d" in attack["damage"]

    abilities = [key for top, key in FAMILIAR_ABILITIES if level >= top]
    resistance = level + 5 if level >= 11 else None
    # An animal familiar is treated as a magical beast (SRD).
    augmented = familiar["creature_type"].startswith("Animal")
    return {
        "name": familiar["name"], "slug": familiar["slug"], "size": familiar["size"],
        "creature_type": familiar["creature_type"], "augmented": augmented, "master_level": level,
        "hp": max(1, master["hp"] // 2),
        "initiative": familiar["initiative"],
        "speed": familiar["speed"],
        "ac": familiar["ac"] + armor, "natural_armor_adjustment": armor,
        "ac_text": familiar["ac_text"],
        "bab": master["bab"], "grapple": familiar["grapple"] + bab_change,
        "attacks": attacks, "space_reach": familiar["space_reach"],
        "special_attacks": familiar["special_attacks"], "special_qualities": familiar["special_qualities"],
        "saves": saves,
        "abilities": [{"key": key, "label": key.upper(), "score": scores.get(key),
                       "modifier": mods.get(key, 0) if scores.get(key) is not None else None}
                      for key in ("str", "dex", "con", "int", "wis", "cha")],
        "skills": skill_rows, "feats": list(familiar["feats"]),
        "familiar_abilities": abilities, "spell_resistance": resistance,
        "special_abilities": list(familiar["special_abilities"]),
        "master_benefit": familiar["master_benefit"],
        "description": familiar.get("description", ""),
        "improved": familiar["improved"], "alignment": familiar["alignment"],
    }


def validate_familiar(entry):
    """Check the structured fields of a familiar; raise ValueError."""
    from .alignment import ALIGNMENTS
    from .effects import validate_effects

    if entry.get("alignment") and entry["alignment"] not in ALIGNMENTS:
        raise ValueError(f"Unknown alignment {entry['alignment']!r}: one of {', '.join(ALIGNMENTS)}.")
    attacks = entry.get("attacks")
    if not isinstance(attacks, list):
        raise ValueError("Attacks must be a list.")
    for number, attack in enumerate(attacks, start=1):
        if not isinstance(attack, dict) or not isinstance(attack.get("name"), str) \
                or not isinstance(attack.get("bonus"), int) or not isinstance(attack.get("damage"), str):
            raise ValueError(f'Attack {number}: needs "name", "bonus" (a whole number) and "damage".')
    saves = entry.get("saves")
    if not isinstance(saves, dict) or any(not isinstance(saves.get(k), int) for k in SAVE_ABILITY):
        raise ValueError('Saves need whole numbers for "fort", "ref" and "will".')
    abilities = entry.get("abilities")
    if not isinstance(abilities, dict) or any(
            k not in abilities or not (abilities[k] is None or isinstance(abilities[k], int))
            for k in ("str", "dex", "con", "int", "wis", "cha")):
        raise ValueError("Abilities need str, dex, con, int, wis and cha (a whole number or null).")
    skills = entry.get("skills")
    if not isinstance(skills, dict) or any(not isinstance(v, int) for v in skills.values()):
        raise ValueError("Skills must map names to whole-number totals.")
    if not isinstance(entry.get("boost_tags", []), list):
        raise ValueError("Boost tags must be a list.")
    validate_effects(entry.get("master_effects") or [])

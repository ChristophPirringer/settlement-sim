"""Structured effects (bonuses and penalties) and the 3.5 stacking rule.

Pure Python, no Django.

An effect is a dictionary:

    {"target": "save.fort", "bonus": 2, "type": "racial", "condition": "poison"}

target:    what changes: see FIXED_TARGETS, or "skill.<name>" for a skill
bonus:     a whole number other than 0 (below 0 is a penalty)
type:      the bonus type; bonuses of the same type do not stack (BONUS_TYPES)
condition: optional text saying when the effect applies; without it, always
spells:    for the spell targets only: which spells it is for, {"school":
           "Illusion"}, {"subschool": "Healing"} or {"descriptor": "Good"};
           on a feat "choice" means the school chosen for it (Spell Focus)
choice:    on a feat only: the effect counts only with this choice (Weapon
           Focus with "ray")

Spell targets (engine/spell_rolls.py): "caster_level", "spell_dc",
"caster_level_check" (to overcome spell resistance) and "ray_attack".

Racial traits, feats, domains and magic items use this format.
"""
import re

BONUS_TYPES = frozenset({
    "untyped", "racial", "size", "natural_armor", "armor", "shield", "deflection",
    "dodge", "enhancement", "morale", "luck", "insight", "competence", "resistance",
    "sacred", "profane", "circumstance", "synergy", "alchemical", "inherent",
})

# Bonuses of these types add up. For every other type only the highest bonus
# counts. Penalties always add up (a simplification of the 3.5 rule).
STACKING_TYPES = frozenset({"untyped", "dodge", "circumstance", "synergy"})

SAVES = ("save.fort", "save.ref", "save.will")

# Targets that are not skills. "save.all" stands for all three saves.
ABILITY_TARGETS = ("ability.str", "ability.dex", "ability.con",
                   "ability.int", "ability.wis", "ability.cha")

FIXED_TARGETS = frozenset({
    *SAVES, "save.all", "ac", "attack", "initiative", "skill_points", "bonus_feats",
    *ABILITY_TARGETS, "speed", "hp",
})
SPELL_TARGETS = frozenset({"caster_level", "spell_dc", "caster_level_check", "ray_attack"})
SPELL_FILTERS = ("school", "subschool", "descriptor")

_SKILL_TARGET = re.compile(r"skill\.[a-z0-9]+(-[a-z0-9]+)*")
EFFECT_KEYS = frozenset({"target", "bonus", "type", "condition", "spells", "choice"})
MAX_CONDITION_LENGTH = 100

_LABELS = {
    "save.fort": "Fortitude saves",
    "save.ref": "Reflex saves",
    "save.will": "Will saves",
    "save.all": "all saving throws",
    "ac": "AC",
    "attack": "attack rolls",
    "skill_points": "skill points per level",
    "bonus_feats": "bonus feats",
    "initiative": "initiative",
    "ability.str": "Strength", "ability.dex": "Dexterity", "ability.con": "Constitution",
    "ability.int": "Intelligence", "ability.wis": "Wisdom", "ability.cha": "Charisma",
    "speed": "speed (feet)",
    "caster_level": "caster level",
    "spell_dc": "spell save DCs",
    "caster_level_check": "caster level checks against spell resistance",
    "ray_attack": "attack rolls with rays",
}


def validate_effect(effect):
    """Raise ValueError with a readable message if the effect is unusable."""
    if not isinstance(effect, dict):
        raise ValueError("An effect must be a dictionary.")
    unknown = set(effect) - EFFECT_KEYS
    if unknown:
        raise ValueError(f"Unknown key(s): {sorted(unknown)}.")
    for key in ("target", "bonus", "type"):
        if key not in effect:
            raise ValueError(f"The effect needs '{key}'.")

    target = effect["target"]
    if not isinstance(target, str) or not (
        target in FIXED_TARGETS or target in SPELL_TARGETS or _SKILL_TARGET.fullmatch(target)
    ):
        raise ValueError(f"Unknown target {target!r}.")
    if "spells" in effect:
        spells = effect["spells"]
        if target not in SPELL_TARGETS:
            raise ValueError("Only spell targets can be for some spells.")
        if spells != "choice" and not (
                isinstance(spells, dict) and len(spells) == 1 and set(spells) <= set(SPELL_FILTERS)
                and all(isinstance(v, str) and v.strip() for v in spells.values())):
            raise ValueError('"spells" must be "choice" or one of {"school": ...}, {"subschool": ...}, '
                             '{"descriptor": ...}.')
    if "choice" in effect and not (isinstance(effect["choice"], str) and effect["choice"].strip()):
        raise ValueError('"choice" must be a non-empty text.')

    bonus = effect["bonus"]
    # bool is a kind of int in Python, so True would otherwise pass as 1.
    if isinstance(bonus, bool) or not isinstance(bonus, int) or bonus == 0:
        raise ValueError("The bonus must be a whole number other than 0.")

    if not isinstance(effect["type"], str) or effect["type"] not in BONUS_TYPES:
        raise ValueError(f"Unknown bonus type {effect['type']!r}.")

    if "condition" in effect:
        condition = effect["condition"]
        if (
            not isinstance(condition, str)
            or not condition.strip()
            or len(condition) > MAX_CONDITION_LENGTH
        ):
            raise ValueError("The condition must be a short, non-empty text.")


def validate_effects(effects):
    """Validate a list of effects; the message names the effect that is wrong."""
    if not isinstance(effects, list):
        raise ValueError("Effects must be a list.")
    for number, effect in enumerate(effects, start=1):
        try:
            validate_effect(effect)
        except ValueError as error:
            raise ValueError(f"Effect {number}: {error}")


def expand_target(target):
    """The concrete targets behind a target: "save.all" is the three saves."""
    return SAVES if target == "save.all" else (target,)


def stacked_total(effects):
    """The total of effects that all apply to the same thing, by the stacking rule."""
    total = 0
    best = {}  # for each non-stacking type, the highest bonus so far
    for effect in effects:
        bonus, kind = effect["bonus"], effect["type"]
        if bonus < 0 or kind in STACKING_TYPES:
            total += bonus
        else:
            best[kind] = max(best.get(kind, 0), bonus)
    return total + sum(best.values())


def _relevant(effects, target):
    return [e for e in effects if target in expand_target(e["target"])]


def total_bonus(effects, target):
    """The bonus that always applies to a concrete target (conditions ignored)."""
    always = [e for e in _relevant(effects, target) if not e.get("condition")]
    return stacked_total(always)


def conditional_extras(effects, target):
    """The extra bonus in each situation: a dict of condition -> extra.

    The extra is what the total grows by when that condition holds, so it
    respects stacking: a +2 racial bonus on top of an always-on +1 racial
    bonus adds only 1. Conditions that add nothing are left out.
    """
    relevant = _relevant(effects, target)
    always = [e for e in relevant if not e.get("condition")]
    base = stacked_total(always)

    extras = {}
    for condition in sorted({e["condition"] for e in relevant if e.get("condition")}):
        here = [e for e in relevant if e.get("condition") == condition]
        extra = stacked_total(always + here) - base
        if extra:
            extras[condition] = extra
    return extras


def summarize(effects):
    """For every concrete target the effects touch: (always, extras)."""
    targets = sorted({t for e in effects for t in expand_target(e["target"])})
    return {t: (total_bonus(effects, t), conditional_extras(effects, t)) for t in targets}


def target_label(target):
    """A readable name for a target, e.g. "Listen checks"."""
    if target in _LABELS:
        return _LABELS[target]
    if _SKILL_TARGET.fullmatch(target):
        return target[len("skill."):].replace("-", " ").title() + " checks"
    raise ValueError(f"Unknown target {target!r}.")


def describe_effect(effect):
    """One effect as text, e.g. "+2 racial bonus to Listen checks"."""
    kind = "bonus" if effect["bonus"] > 0 else "penalty"
    kind_of_bonus = effect["type"].replace("_", " ")
    text = f"{effect['bonus']:+d} {kind_of_bonus} {kind} to {target_label(effect['target'])}"
    if effect.get("condition"):
        text += f" ({effect['condition']})"
    spells = effect.get("spells")
    if spells == "choice":
        text += " (spells of the chosen school)"
    elif isinstance(spells, dict) and spells:
        text += f" ({next(iter(spells.values()))} spells)"
    if effect.get("choice"):
        text += f" (when chosen for {effect['choice']})"
    return text
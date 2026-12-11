"""Spellcasting of generated people. Pure Python, no Django.

A class's spellcasting (classes.json, "spellcasting"):
  kind:    "arcane" or "divine"
  style:   "spontaneous" (bard, sorcerer: a fixed set of spells known),
           "spellbook" (wizard: a spellbook, prepares from it) or
           "prepared" (cleric, druid, paladin, ranger, adept: prepare from the
           whole class list each day)
  ability: the casting ability ("cha", "int", "wis")
  list:    the class spell list (a class slug in Spell.class_levels)
  domains: how many domains the caster has (cleric: 2)
  domain_slots: one extra slot per spell level from 1st, for a domain spell
  caster_level_ratio: caster level per class level (paladin, ranger: 0.5)

3.5 rules: spells per day come from the class table plus bonus spells for a
high casting ability (1 + (modifier - spell level) // 4 for every spell level
from 1st up to the modifier). A caster needs an ability score of at least 10
+ the spell level to cast spells of that level. A "—" in the table (None
here) means no spells of that level at all, even with bonus spells; a 0 means
only bonus spells.

Spells chosen by generated people (prepared casters prepare from the whole
list each day; they get no fixed choice):
- spontaneous: as many spells known as the class table says, by weighted
  draw (personal noise, a bias by profession);
- spellbook: every 0-level spell, 3 + Int modifier 1st-level spells, and 2
  new spells of levels they can cast at every wizard level after the first.

PROVISIONAL weights (my assumptions): change them here.
"""
import math

from .abilities import modifier
from .alignment import spell_alignment_factor, spell_allowed

SPELL_NOISE = 0.6
# Spells of these schools (or subschools) are this much more likely, by the
# profession's category.
CATEGORY_SCHOOLS = {
    "healing": {"Healing": 4, "Conjuration": 1.5},
    "religious": {"Healing": 2, "Abjuration": 1.5},
    "magical": {"Divination": 1.5, "Transmutation": 1.5},
    "learned": {"Divination": 2},
    "martial": {"Evocation": 2, "Abjuration": 1.5},
    "criminal": {"Illusion": 2, "Enchantment": 1.5},
    "performance": {"Illusion": 1.5, "Enchantment": 2},
    "trade": {"Divination": 1.5, "Enchantment": 1.5},
    "craft": {"Transmutation": 2},
    "wilderness": {"Transmutation": 1.5, "Conjuration": 1.5},
    "animal": {"Transmutation": 1.5},
    "farming": {"Transmutation": 1.5},
}
# A spellbook's new spells favour the highest level the wizard can cast.
HIGHEST_LEVEL_WEIGHT = 3
FIRST_LEVEL_SPELLBOOK = 3  # + Int modifier
SPELLS_PER_WIZARD_LEVEL = 2


def bonus_spells(ability_modifier, spell_level):
    """Bonus spells per day for a casting ability modifier (3.5)."""
    if spell_level == 0 or ability_modifier < spell_level:
        return 0
    return 1 + (ability_modifier - spell_level) // 4


# Paladins and rangers (the classes with a caster_level_ratio) get their
# first spells at 4th level; before that they have no caster level.
HALF_CASTER_FIRST_LEVEL = 4


def caster_level(class_level, spellcasting):
    """The caster level for a class level (0: no spells yet)."""
    if not spellcasting:
        return 0
    ratio = spellcasting.get("caster_level_ratio")
    if not ratio:
        return class_level
    return int(class_level * ratio) if class_level >= HALF_CASTER_FIRST_LEVEL else 0


def spells_per_day(row, score, spellcasting):
    """Spells per day at one class level: [{"level", "count", "domain"}].

    row:   the class's progression entry for that level.
    score: the casting ability score.
    count is None if the class cannot cast that level yet; domain is the
    number of extra domain slots (cleric: 1 from 1st level).
    """
    result = []
    if not spellcasting or "spells_per_day" not in row:
        return result
    ability_modifier = modifier(score)
    for spell_level, base in zip(row["spell_levels"], row["spells_per_day"]):
        if base is None:
            continue
        if score < 10 + spell_level:
            count = 0  # too low an ability score to cast spells of this level
        else:
            count = base + bonus_spells(ability_modifier, spell_level)
        castable = score >= 10 + spell_level
        domain = 1 if spellcasting.get("domain_slots") and spell_level >= 1 and castable else 0
        result.append({"level": spell_level, "count": count, "domain": domain})
    return result


def highest_castable(row, score):
    """The highest spell level a caster can cast at this class level, or -1."""
    best = -1
    for spell_level, base in zip(row.get("spell_levels", ()), row.get("spells_per_day", ())):
        if base is not None and score >= 10 + spell_level:
            if base > 0 or bonus_spells(modifier(score), spell_level) > 0 or spell_level == 0:
                best = max(best, spell_level)
    return best


def _weights(rng, spells, category, alignment=None, strict=False):
    """{slug: weight} with personal noise, the category's school bias and the
    caster's alignment (engine/alignment.py).

    spells: {slug: (school, subschool)} or {slug: (school, subschool, descriptors)}.
    strict: divine casters never take spells of an opposed alignment.
    """
    bias = CATEGORY_SCHOOLS.get(category, {})
    weights = {}
    for slug in sorted(spells):
        school, subschool, *rest = spells[slug]
        descriptors = rest[0] if rest else ()
        noise = math.exp(rng.gauss(0, SPELL_NOISE))  # drawn for every spell: stable streams
        if not spell_allowed(descriptors, alignment, strict):
            continue
        weight = bias.get(subschool, bias.get(school, 1.0))
        weight *= spell_alignment_factor(descriptors, alignment)
        weights[slug] = weight * noise
    return weights


def _pick(rng, weights, count, exclude=()):
    """Up to `count` different slugs, by weight."""
    remaining = {slug: w for slug, w in weights.items() if slug not in exclude}
    picks = []
    while remaining and len(picks) < count:
        keys = sorted(remaining)
        pick = rng.choices(keys, [remaining[k] for k in keys])[0]
        picks.append(pick)
        del remaining[pick]
    return picks


def spells_known(rng, row, score, class_list, category=None, alignment=None, strict=False):
    """Spells known by a spontaneous caster at one class level: {level: [slugs]}.

    class_list: dict of spell level -> {slug: (school, subschool)}.
    A spell level the caster cannot cast (score too low) gets no spells.
    """
    known = {}
    for spell_level, count in zip(row.get("spell_levels", ()), row.get("spells_known") or ()):
        if not count or score < 10 + spell_level:
            continue
        candidates = class_list.get(spell_level, {})
        weights = _weights(rng, candidates, category, alignment, strict)
        known[spell_level] = sorted(_pick(rng, weights, count))
    return known


def spellbook(rng, progression, level, score, class_list, category=None, alignment=None,
              strict=False):
    """A wizard's spellbook at a class level: {spell level: [slugs]}."""
    book = {0: sorted(class_list.get(0, {}))}
    first = max(1, FIRST_LEVEL_SPELLBOOK + modifier(score)) if score >= 11 else 0
    weights_by_level = {lvl: _weights(rng, spells, category, alignment, strict)
                        for lvl, spells in sorted(class_list.items())}
    if first:
        book[1] = _pick(rng, weights_by_level.get(1, {}), first)
    for current in range(2, level + 1):
        row = progression[current - 1]
        top = highest_castable(row, score)
        if top < 1:
            continue
        levels = list(range(1, top + 1))
        for _ in range(SPELLS_PER_WIZARD_LEVEL):
            spell_level = rng.choices(
                levels, [HIGHEST_LEVEL_WEIGHT if lvl == top else 1 for lvl in levels])[0]
            pick = _pick(rng, weights_by_level.get(spell_level, {}), 1,
                         exclude=book.get(spell_level, ()))
            if pick:
                book.setdefault(spell_level, []).extend(pick)
    return {lvl: sorted(slugs) for lvl, slugs in sorted(book.items()) if slugs}


def choose_domains(rng, domains, count):
    """`count` different domains from the deity's (only those with rules data)."""
    domains = sorted(domains)
    rng.shuffle(domains)
    return sorted(domains[:count])

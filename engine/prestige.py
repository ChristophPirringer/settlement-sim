"""Prestige classes: their requirements, and how their levels advance the
spellcasting of a class taken before. Pure Python, no Django.

Requirements (CharacterClass.requirements, classes.json) are a list; every
entry must be met. The kinds (fluff that cannot be checked is left out):
  {"race": ["elf", "half-elf"]}
  {"base_attack": 6}
  {"skill": "Hide", "ranks": 8}            a subject skill ("Perform") is met by
                                           any subject; "count": 2 asks for
                                           that many subjects
  {"feat": "dodge"}                        "choice": [...] one of these choices,
                                           "choice_prefix": "Knowledge",
                                           "count": 2 that many times
  {"feat_type": ["Metamagic"], "count": 1} feats of these types
  {"casts": "arcane", "spell_level": 3}    can cast spells of that level;
                                           "style": "spontaneous" without
                                           preparation
  {"spell": "mage-hand"}                   can cast that spell
  {"school": "divination", "count": 7, "min_level": 3}
                                           that many spells of the school, one
                                           of them of min_level or higher
  {"schools": 5, "spell_level": 5}         spells of that level or higher from
                                           that many schools
  {"class_feature": "sneak-attack", "dice": 2}
  {"language": "Draconic"}
  {"proficiency": "martial"}               all martial weapons
The alignment a class needs is its allowed_alignments, as for base classes.

A character as requirements see it (a dict):
  race, alignment, bab, skills {name: ranks}, feats [{"slug", "choice"}],
  feat_types {feat slug: [types]}, languages [names], proficiencies [kinds],
  class_features {feature slug: dice or 1},
  casting [{"kind", "style", "highest", "spells": {slug: (level, school)}}].
Spells a prepared caster can cast are those of its whole list up to the
highest level it can cast; a spontaneous caster's or a wizard's are those
known or in the spellbook.
"""
from .skills import base_skill

ALL_ALIGNMENTS = ("LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE")


KINDS = ("race", "base_attack", "skill", "feat", "feat_type", "casts", "spell", "school",
         "schools", "class_feature", "language", "proficiency")


def validate_requirements(requirements):
    """Raise ValueError unless requirements is a list of known kinds."""
    if not isinstance(requirements, list):
        raise ValueError("Requirements must be a list.")
    for need in requirements:
        if not isinstance(need, dict) or not any(kind in need for kind in KINDS):
            raise ValueError(f"Unknown requirement {need!r}: each needs one of {', '.join(KINDS)}.")


def unmet(character, requirements, allowed_alignments=()):
    """The requirements a character does not meet (empty: may enter)."""
    missing = []
    if allowed_alignments and character.get("alignment") not in allowed_alignments:
        missing.append({"alignment": list(allowed_alignments)})
    for need in requirements:
        if not meets_one(character, need):
            missing.append(need)
    return missing


def meets_one(character, need):
    if "race" in need:
        return character.get("race") in need["race"]
    if "base_attack" in need:
        return character.get("bab", 0) >= need["base_attack"]
    if "skill" in need:
        return _skill_ok(character.get("skills") or {}, need)
    if "feat" in need:
        return _feat_ok(character.get("feats") or [], need)
    if "feat_type" in need:
        types = character.get("feat_types") or {}
        count = sum(1 for feat in character.get("feats") or ()
                    if set(types.get(feat["slug"], ())) & set(need["feat_type"]))
        return count >= need.get("count", 1)
    if "casts" in need:
        return any(entry["kind"] == need["casts"] and entry["highest"] >= need["spell_level"]
                   and (not need.get("style") or entry["style"] == need["style"])
                   for entry in character.get("casting") or ())
    if "spell" in need:
        return any(need["spell"] in _castable(entry) for entry in character.get("casting") or ())
    if "school" in need:
        spells = {slug: info for entry in character.get("casting") or ()
                  for slug, info in _castable(entry).items()}
        of_school = [level for level, school in spells.values()
                     if (school or "").lower() == need["school"]]
        return (len(of_school) >= need.get("count", 1)
                and max(of_school, default=-1) >= need.get("min_level", 0))
    if "schools" in need:
        schools = {(school or "").lower() for entry in character.get("casting") or ()
                   for level, school in _castable(entry).values()
                   if level >= need["spell_level"]}
        return len(schools) >= need["schools"]
    if "class_feature" in need:
        return (character.get("class_features") or {}).get(need["class_feature"], 0) >= need.get("dice", 1)
    if "language" in need:
        return need["language"] in (character.get("languages") or ())
    if "proficiency" in need:
        return need["proficiency"] in (character.get("proficiencies") or ())
    return True  # an unknown kind does not block


def _skill_ok(skills, need):
    wanted = need["skill"]
    count = sum(1 for name, ranks in skills.items()
                if (name == wanted or base_skill(name) == wanted) and ranks >= need["ranks"])
    return count >= need.get("count", 1)


def _feat_ok(feats, need):
    count = 0
    for feat in feats:
        if feat["slug"] != need["feat"]:
            continue
        choice = feat.get("choice") or ""
        if need.get("choice") and choice not in need["choice"]:
            continue
        if need.get("choice_prefix") and not choice.startswith(need["choice_prefix"]):
            continue
        count += 1
    return count >= need.get("count", 1)


def _castable(entry):
    """{spell slug: (level, school)} a casting entry can cast."""
    return {slug: info for slug, info in (entry.get("spells") or {}).items()
            if info[0] <= entry["highest"]}


def casting_levels(totals, configs, progressions):
    """The spellcasting level of each casting class after prestige levels
    advance it: {class: (spellcasting level, extra caster levels)}.

    totals: {class: class level}, in the order taken (engine/multiclass);
    configs: {class: spellcasting config or None};
    progressions: {class: progression rows}. A prestige row with
    "casting": ["arcane"] adds a level to an arcane casting class taken
    before ("divine", or "any" for either); "caster_level": ["divine"] adds
    to the caster level only (the hierophant). The level goes to the class
    of that kind with the most levels (the first taken among equals): the
    SRD lets the player choose, the generator always takes that one.
    """
    casters = {slug: levels for slug, levels in totals.items() if configs.get(slug)}
    order = list(totals)
    effective = dict(casters)
    extra = {slug: 0 for slug in casters}

    def target(kind):
        fitting = [slug for slug in casters
                   if kind == "any" or configs[slug].get("kind") == kind]
        if not fitting:
            return None
        return min(fitting, key=lambda slug: (-casters[slug], order.index(slug)))

    for slug, levels in totals.items():
        for row in (progressions.get(slug) or ())[:levels]:
            for kind in row.get("casting", ()):
                chosen = target(kind)
                if chosen:
                    effective[chosen] += 1
            for kind in row.get("caster_level", ()):
                chosen = target(kind)
                if chosen:
                    extra[chosen] += 1
    return {slug: (effective[slug], extra[slug]) for slug in casters}

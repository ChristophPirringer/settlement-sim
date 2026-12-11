"""The character sheet: hand edits and the rules checks on them.

A user may change anything on a sheet of their own settlement. What follows
from the rules is worked out again after an edit (recompute): class features,
spells per day and caster level. What the person chose (skills, feats,
spells, domains) stays as entered; where it breaks a rule, the sheet shows a
warning (sheet_warnings) instead of refusing the edit.
"""
from django.utils.translation import gettext as _

from engine.abilities import ABILITIES, modifier
from engine.alignment import DEITY_BOUND_CLASSES, allowed_for, domain_allowed
from engine.class_features import features_at
from engine.effects import total_bonus
from engine.feats import REPEATABLE, Character, general_feat_levels, meets
from engine.progression import base_attack_bonus
from engine.skills import is_class_skill, skill_points_by_level
from engine.spellcasting import caster_level, highest_castable, spells_per_day
from rules.models import Feat, Spell


def scores_of(person):
    return {ability: getattr(person, f"{ability}_score") for ability in ABILITIES}


def recompute(person):
    """Work out the rules-derived parts of the sheet again (not saved here)."""
    cls = person.character_class
    if cls is None:
        person.class_features, person.spellcasting = [], {}
        return
    progression = cls.progression or []
    level = max(1, min(person.level, len(progression) or person.level))
    person.class_features = (features_at(progression, level, cls.features or [])
                             if progression else [])
    config = cls.spellcasting or {}
    if not config or not progression:
        person.spellcasting = {}
        return
    old = person.spellcasting or {}
    same_list = old.get("list") == config["list"]
    row = progression[level - 1]
    magic = {
        "list": config["list"], "style": config["style"], "kind": config["kind"],
        "ability": config["ability"], "caster_level": caster_level(person.level, config),
        "per_day": spells_per_day(row, scores_of(person)[config["ability"]], config),
    }
    # The person's own choices stay while they keep the same spell list.
    for key in ("known", "spellbook", "domains"):
        if same_list and old.get(key):
            magic[key] = old[key]
    person.spellcasting = magic


def _expected_feats(person, race_effects):
    """How many feats the rules give at this level: general feats, the human
    extra feat and the class's bonus and granted feats."""
    count = len(general_feat_levels(person.level))
    count += total_bonus(race_effects, "bonus_feats")
    grants = person.character_class.feat_grants or {}
    count += sum(len(slugs) for level, slugs in (grants.get("granted") or {}).items()
                 if int(level) <= person.level)
    for bonus in grants.get("bonus", ()):
        count += sum(1 for level in bonus["levels"] if level <= person.level)
    for steps in (grants.get("styles") or {}).values():
        count += sum(1 for level in steps if int(level) <= person.level)
        break  # one combat style
    return count


def skill_budget(person, race_effects=None):
    """What a person's skill ranks cost (3.5): a class skill 1 point per rank,
    a cross-class skill 1 point per half rank; at most level + 3 ranks, half
    that cross-class. Classes that pick their class skills (the expert) count
    every skill as a class skill. Returns a dict:
    class_skill and cost and limits ({skill: ...}), spent, available."""
    cls = person.character_class
    if race_effects is None:
        race_effects = [e for trait in person.race.traits.all() for e in trait.effects]
    experts_choose = bool(cls.free_class_skills)
    cap = person.level + 3
    class_skill, cost, limits = {}, {}, {}
    for name, ranks in (person.skills or {}).items():
        own = experts_choose or is_class_skill(name, cls.class_skills)
        class_skill[name] = own
        cost[name] = ranks if own else ranks * 2
        limits[name] = cap if own else cap / 2
    available = sum(skill_points_by_level(
        cls.skill_points_per_level, modifier(scores_of(person)["int"]), max(1, person.level),
        total_bonus(race_effects, "skill_points")))
    return {"class_skill": class_skill, "cost": cost, "limits": limits,
            "spent": sum(cost.values()), "available": available}


def sheet_warnings(person):
    """Rules problems on a sheet, as readable sentences (empty: all fine)."""
    cls = person.character_class
    if cls is None or not person.is_resident:
        return []
    warnings = []
    scores = scores_of(person)
    race_effects = [e for trait in person.race.traits.all() for e in trait.effects]

    # Alignment: class rules, and one step from the deity for clerics and paladins.
    if person.alignment:
        if cls.allowed_alignments and person.alignment not in cls.allowed_alignments:
            warnings.append(_("A %(cls)s cannot be %(alignment)s.") % {
                "cls": cls.name, "alignment": person.get_alignment_display()})
        elif (cls.slug in DEITY_BOUND_CLASSES and person.deity
              and person.alignment not in allowed_for(
                  cls.allowed_alignments, person.deity.alignment, devout=True)):
            warnings.append(_("A %(cls)s's alignment must be within one step of their "
                              "deity's (%(deity)s).") % {
                "cls": cls.name, "deity": person.deity.get_alignment_display()})

    progression = cls.progression or []
    if progression and person.level > len(progression):
        warnings.append(_("The class table goes up to level %(max)s.") % {"max": len(progression)})

    # Skills: ranks per skill and points spent.
    if person.skills:
        budget = skill_budget(person, race_effects)
        for name, ranks in person.skills.items():
            if ranks > budget["limits"][name]:
                warnings.append(_("%(skill)s: %(ranks)s ranks, at most %(limit)s at this level.")
                                % {"skill": name, "ranks": ranks, "limit": budget["limits"][name]})
        if budget["spent"] > budget["available"]:
            warnings.append(_("Skills: %(spent)s skill points spent, %(available)s available.")
                            % {"spent": budget["spent"], "available": budget["available"]})

    # Feats: known, prerequisites, repeats, number.
    feats = {feat.slug: feat for feat in Feat.objects.filter(
        slug__in={f["slug"] for f in person.feats})}
    character = Character(
        cls.slug, person.level, scores, base_attack_bonus(person.level, cls.bab_progression),
        person.skills or {}, caster_level(person.level, cls.spellcasting), set(),
    )
    character.feats = [dict(f) for f in person.feats]
    seen = set()
    for feat in person.feats:
        rules = feats.get(feat["slug"])
        if rules is None:
            warnings.append(_("Unknown feat: %(slug)s.") % {"slug": feat["slug"]})
            continue
        if feat["slug"] in seen and feat["slug"] not in REPEATABLE:
            warnings.append(_("%(feat)s is taken twice.") % {"feat": rules.name})
        seen.add(feat["slug"])
        if feat.get("source") in ("class", "class bonus", "combat style"):
            continue  # granted by the class regardless of prerequisites
        checkable = [need for need in rules.prerequisites
                     if "text" not in need and "class_feature" not in need]
        if not meets(character, checkable, feat.get("choice")):
            warnings.append(_("%(feat)s: prerequisites not met (%(text)s).") % {
                "feat": rules.name, "text": rules.prerequisites_text or "—"})
    expected = _expected_feats(person, race_effects)
    if len(person.feats) != expected:
        warnings.append(_("%(count)s feats; the rules give %(expected)s at this level.")
                        % {"count": len(person.feats), "expected": expected})

    # Spells: on the class list, castable, as many as the table allows.
    magic = person.spellcasting or {}
    if magic:
        config = cls.spellcasting or {}
        list_name = magic.get("list")
        row = progression[min(person.level, len(progression)) - 1] if progression else {}
        score = scores.get(magic.get("ability", ""), 10)
        top = highest_castable(row, score) if row else -1
        chosen = {"known": magic.get("known") or {}, "spellbook": magic.get("spellbook") or {}}
        slugs = {s for book in chosen.values() for spells in book.values() for s in spells}
        spells = {spell.slug: spell for spell in Spell.objects.filter(slug__in=slugs)}
        for key, book in chosen.items():
            for level, picked in book.items():
                for slug in picked:
                    spell = spells.get(slug)
                    if spell is None:
                        warnings.append(_("Unknown spell: %(slug)s.") % {"slug": slug})
                    elif spell.class_levels.get(list_name) != int(level):
                        warnings.append(_("%(spell)s is not a level %(level)s %(list)s spell.")
                                        % {"spell": spell.name, "level": level, "list": list_name})
                    elif int(level) > top:
                        warnings.append(_("%(spell)s: level %(level)s spells cannot be cast yet.")
                                        % {"spell": spell.name, "level": level})
        known_table = dict(zip(row.get("spell_levels", ()), row.get("spells_known") or ()))
        for level, picked in chosen["known"].items():
            allowed = known_table.get(int(level)) or 0
            if len(picked) > allowed:
                warnings.append(_("%(count)s level %(level)s spells known; the table allows "
                                  "%(allowed)s.") % {"count": len(picked), "level": level,
                                                     "allowed": allowed})
        domains = magic.get("domains") or []
        if config.get("domains"):
            if len(domains) != config["domains"]:
                warnings.append(_("%(count)s domains; a %(cls)s has %(expected)s.") % {
                    "count": len(domains), "cls": cls.name, "expected": config["domains"]})
            deity_domains = (set(person.deity.domains.values_list("slug", flat=True))
                             if person.deity else set())
            for slug in domains:
                if person.deity and slug not in deity_domains:
                    warnings.append(_("The %(domain)s domain is not one of %(deity)s's.")
                                    % {"domain": slug, "deity": person.deity.name})
                if not domain_allowed(slug, person.alignment):
                    warnings.append(_("The %(domain)s domain needs a matching alignment.")
                                    % {"domain": slug})
    return warnings


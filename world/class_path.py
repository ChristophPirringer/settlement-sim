"""A person's classes as the rules see them: the numbers of the class path
(engine/multiclass.py) worked out from the rules.CharacterClass rows.

The functions take the path ([{"class", "levels"}]) and the classes it uses
({slug: CharacterClass}); classes_of(person) loads those for a person.
"""
import re

from django.utils.translation import gettext as _

from engine.class_features import features_at
from engine.multiclass import (
    class_totals,
    multiclass_bab,
    multiclass_saves,
    skill_points_per_level,
    spellcasting_levels,
    union_class_skills,
)
from engine.skills import is_class_skill
from engine.spellcasting import caster_level, highest_castable
from rules.models import CharacterClass


def classes_of(person):
    """{slug: CharacterClass} of the classes on a person's path (only those
    that still exist)."""
    slugs = {step["class"] for step in person.class_path}
    own = person.character_class
    if own is not None and slugs <= {own.slug}:
        return {own.slug: own}
    return {cls.slug: cls for cls in CharacterClass.objects.filter(slug__in=slugs)}


def known_path(path, classes):
    """The path without classes that no longer exist."""
    return [step for step in path if step["class"] in classes and step["levels"] > 0]


def path_bab(path, classes):
    totals = class_totals(path)
    return multiclass_bab(totals, {slug: classes[slug].bab_progression for slug in totals})


def path_saves(path, classes):
    """(Fortitude, Reflex, Will) base saves."""
    totals = class_totals(path)
    return multiclass_saves(totals, {
        slug: (classes[slug].fort_progression, classes[slug].ref_progression,
               classes[slug].will_progression) for slug in totals})


def path_skill_points(path, classes, int_modifier, bonus=0):
    """Skill points gained at each character level."""
    return skill_points_per_level(
        path, {slug: classes[slug].skill_points_per_level for slug in class_totals(path)},
        int_modifier, bonus)


def path_class_skills(path, classes):
    """The class skills of all the classes, and the number of skills a class
    that picks its own (the expert) adds (the most of any class)."""
    totals = class_totals(path)
    skills = union_class_skills(totals, {slug: classes[slug].class_skills for slug in totals})
    free = max((classes[slug].free_class_skills or 0 for slug in totals), default=0)
    return skills, free


def class_skill_test(path, classes):
    """function(skill name) -> whether it is a class skill. A class that picks
    its class skills (the expert) makes every skill one."""
    skills, free = path_class_skills(path, classes)
    return lambda name: bool(free) or is_class_skill(name, skills)


def path_features(path, classes):
    """The class features of every class at its class level. Each feature
    carries its class ("class") besides its class level ("level")."""
    features = []
    for slug, levels in class_totals(path).items():
        cls = classes[slug]
        progression = cls.progression or []
        if not progression:
            continue
        level = max(1, min(levels, len(progression)))
        features += [dict(feature, **{"class": slug})
                     for feature in features_at(progression, level, cls.features or [])]
    return features


def path_casting(path, classes):
    """[(CharacterClass, spellcasting level, extra caster levels)] of the
    classes that cast spells, the highest first. Prestige levels that add a
    spellcasting level count for the class they advance
    (engine/multiclass.spellcasting_levels)."""
    totals = class_totals(path)
    return [(classes[slug], level, extra) for slug, level, extra in spellcasting_levels(
        totals, {slug: classes[slug].spellcasting for slug in totals},
        {slug: classes[slug].progression for slug in totals})]


def path_caster_level(path, classes):
    """The highest caster level of any class (what feat prerequisites ask for)."""
    return max((caster_level(level, cls.spellcasting) + extra
                for cls, level, extra in path_casting(path, classes)), default=0)


def path_label(path, classes):
    """"Fighter 3 / Rogue 2": the levels in each class, in the order taken."""
    return " / ".join(f"{classes[slug].name if slug in classes else slug} {levels}"
                      for slug, levels in class_totals(path).items())


SNEAK_DICE = re.compile(r"\+(\d+)d6")


def requirement_state(person, path, classes, magic=None):
    """A person as prestige requirements see them (engine/prestige.py):
    now, with every class on the path. magic: their worked-out spellcasting
    (world/sheet.recompute); spells of prepared casters are their whole
    list up to the highest level they can cast."""
    from rules.models import Feat, Spell

    from .sheet import casting_entries, scores_of

    scores = scores_of(person)
    feats = list(person.feats or ())
    feat_types = dict(Feat.objects.filter(slug__in={f["slug"] for f in feats}).values_list("slug", "types"))
    martial = any("martial" in ((classes[step["class"]].equipment or {}).get("weapons") or ())
                  for step in path)
    sneak = 0
    for feature in path_features(path, classes):
        if feature.get("slug") == "sneak-attack":
            match = SNEAK_DICE.search(feature["name"])
            sneak += int(match.group(1)) if match else 1
    casting = []
    by_list = {cls.spellcasting["list"]: (cls, level) for cls, level, _extra in path_casting(path, classes)}
    for entry in casting_entries(magic if magic is not None else person.spellcasting):
        if entry.get("list") not in by_list:
            continue
        cls, level = by_list[entry["list"]]
        progression = cls.progression or []
        row = progression[max(1, min(level, len(progression))) - 1] if progression else {}
        highest = highest_castable(row, scores.get(entry.get("ability", ""), 10)) if row else -1
        chosen = {slug for book in ("known", "spellbook")
                  for spells in (entry.get(book) or {}).values() for slug in spells}
        if cls.spellcasting.get("style") == "prepared":
            rows = Spell.objects.filter(class_levels__has_key=entry["list"]).values_list(
                "slug", "class_levels", "school")
        else:
            rows = Spell.objects.filter(slug__in=chosen).values_list("slug", "class_levels", "school")
        spells = {slug: (levels.get(entry["list"], 99), school) for slug, levels, school in rows}
        casting.append({"kind": cls.spellcasting.get("kind"), "style": cls.spellcasting.get("style"),
                        "highest": highest, "spells": spells})
    return {
        "race": person.race.slug if person.race_id else None, "alignment": person.alignment,
        "bab": path_bab(path, classes), "skills": person.skills or {}, "feats": feats,
        "feat_types": feat_types, "languages": person.languages or [],
        "proficiencies": ["martial"] if martial else [],
        "class_features": {"sneak-attack": sneak} if sneak else {}, "casting": casting,
    }


def requirement_text(need):
    """One requirement as a short readable phrase."""
    if "alignment" in need:
        return _("alignment %(list)s") % {"list": ", ".join(need["alignment"])}
    if "race" in need:
        return _("race: %(list)s") % {"list": ", ".join(need["race"])}
    if "base_attack" in need:
        return _("base attack bonus +%(value)s") % {"value": need["base_attack"]}
    if "skill" in need:
        if need.get("count", 1) > 1:
            return _("%(count)s %(skill)s skills at %(ranks)s ranks") % {
                "count": need["count"], "skill": need["skill"], "ranks": need["ranks"]}
        return _("%(skill)s %(ranks)s ranks") % {"skill": need["skill"], "ranks": need["ranks"]}
    if "feat" in need:
        text = need["feat"].replace("-", " ")
        if need.get("choice"):
            text += f" ({' / '.join(need['choice'])})"
        elif need.get("choice_prefix"):
            text += f" ({need['choice_prefix']})"
        if need.get("count", 1) > 1:
            text = _("%(feat)s, %(count)s times") % {"feat": text, "count": need["count"]}
        return text
    if "feat_type" in need:
        return _("%(count)s %(types)s feats") % {"count": need.get("count", 1),
                                                 "types": " / ".join(need["feat_type"]).lower()}
    if "casts" in need:
        return _("casting level %(level)s %(kind)s spells") % {
            "level": need["spell_level"], "kind": need["casts"]}
    if "spell" in need:
        return _("casting %(spell)s") % {"spell": need["spell"].replace("-", " ")}
    if "school" in need:
        return _("%(count)s %(school)s spells, one of level %(level)s or higher") % {
            "count": need.get("count", 1), "school": need["school"], "level": need.get("min_level", 0)}
    if "schools" in need:
        return _("spells of level %(level)s from %(count)s schools") % {
            "level": need["spell_level"], "count": need["schools"]}
    if "class_feature" in need:
        return _("%(feature)s +%(dice)sd6") % {"feature": need["class_feature"].replace("-", " "),
                                                "dice": need.get("dice", 1)}
    if "language" in need:
        return _("speaks %(language)s") % {"language": need["language"]}
    if "proficiency" in need:
        return _("proficient with all martial weapons")
    return str(need)

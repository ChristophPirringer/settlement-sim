"""Characters with more than one class (3.5 multiclass rules, without the
experience penalties). Pure Python, no Django.

A class path is the list a person's levels were taken in:
[{"class": "fighter", "levels": 3}, {"class": "rogue", "levels": 2}] is a
fighter 3 / rogue 2, a 5th-level character who took the first three levels as
a fighter. A class may come back later in the path ("fighter 2, rogue 2,
fighter 1"); its class level then counts on from where it stopped.

What adds up across classes (SRD, "Multiclass Characters"):
- base attack bonus and base saves: each class's own value at its class
  level, summed;
- hit dice and skill points: each level gives those of the class it was
  taken in; the fourfold skill points of 1st level come from the first class;
- class skills: a skill is a class skill if it is one for any of the classes;
- class features, bonus feats and spells: by class level in each class.
For a single class every function below gives what the single-class rules
give.
"""
from .prestige import casting_levels
from .progression import base_attack_bonus, base_save


def total_level(path):
    """The character level: the sum of the levels in every class."""
    return sum(step["levels"] for step in path)


def level_classes(path):
    """The class of each character level: ["fighter", "fighter", "rogue"]."""
    return [step["class"] for step in path for _ in range(step["levels"])]


def class_totals(path, level=None):
    """{class: class level} after the first `level` character levels (all of
    them by default), in the order the classes were first taken."""
    totals = {}
    for slug in level_classes(path)[:level]:
        totals[slug] = totals.get(slug, 0) + 1
    return totals


def class_level_at(path):
    """For each character level, (class, the class level it reached):
    [("fighter", 1), ("fighter", 2), ("rogue", 1)]."""
    seen, result = {}, []
    for slug in level_classes(path):
        seen[slug] = seen.get(slug, 0) + 1
        result.append((slug, seen[slug]))
    return result


def multiclass_bab(totals, bab_of):
    """Base attack bonus: each class's at its class level, summed.

    totals: {class: class level}; bab_of: {class: BAB progression}."""
    return sum(base_attack_bonus(levels, bab_of[slug]) for slug, levels in totals.items())


def multiclass_saves(totals, saves_of):
    """(Fortitude, Reflex, Will) base saves, each class's summed.

    saves_of: {class: (fort, ref, will) progressions}."""
    return tuple(
        sum(base_save(levels, saves_of[slug][which]) for slug, levels in totals.items())
        for which in range(3))


def hit_dice(path, die_of):
    """The hit die of each character level: [10, 10, 10, 6, 6]."""
    return [die_of[slug] for slug in level_classes(path)]


def skill_points_per_level(path, points_of, int_modifier, bonus=0):
    """Skill points gained at each character level: (class + Int, at least 1)
    of the class the level was taken in, four times at 1st level; a racial
    bonus (human: 1) is added the same way."""
    result = []
    for current, slug in enumerate(level_classes(path), start=1):
        gained = max(1, points_of[slug] + int_modifier) + bonus
        result.append(gained * 4 if current == 1 else gained)
    return result


def union_class_skills(totals, skills_of):
    """Every class skill of any of the classes, in a stable order."""
    seen = {}
    for slug in totals:
        for name in skills_of[slug]:
            seen.setdefault(name, None)
    return list(seen)


def combined_grants(path, grants_of):
    """The feat grants of all classes (classes.json "feat_grants"), with
    their class levels turned into character levels.

    grants_of: {class: feat_grants}. A grant at class level 2 of a class
    first taken at character level 4 comes at character level 5. The result
    has the same shape as one class's grants, so engine/feats.plan_feats can
    use it as it is."""
    when = {}  # (class, class level) -> character level
    for current, step in enumerate(class_level_at(path), start=1):
        when[step] = current
    granted, bonus, styles = {}, [], {}
    for slug in class_totals(path):
        grants = grants_of.get(slug) or {}
        for level, slugs in (grants.get("granted") or {}).items():
            at = when.get((slug, int(level)))
            if at:
                granted.setdefault(str(at), []).extend(slugs)
        for grant in grants.get("bonus") or ():
            levels = [when[(slug, level)] for level in grant["levels"] if (slug, level) in when]
            if levels:
                bonus.append({**grant, "levels": levels})
        for name, steps in (grants.get("styles") or {}).items():
            mapped = {str(when[(slug, int(level))]): feat for level, feat in steps.items()
                      if (slug, int(level)) in when}
            styles[name] = mapped
    result = {}
    if granted:
        result["granted"] = granted
    if bonus:
        result["bonus"] = bonus
    if styles:
        result["styles"] = styles
    return result


def casting_classes(totals, configs):
    """The classes that cast spells, as [(class, class level)], the one with
    the most levels first (the first taken among equals).

    configs: {class: spellcasting config or None}."""
    casters = [(slug, levels) for slug, levels in totals.items() if configs.get(slug)]
    order = list(totals)
    return sorted(casters, key=lambda pair: (-pair[1], order.index(pair[0])))


def spellcasting_levels(totals, configs, progressions):
    """[(class, spellcasting level, extra caster levels)] of the casting
    classes, after prestige levels advanced them (engine/prestige.py), the
    highest first (the first taken among equals)."""
    levels = casting_levels(totals, configs, progressions)
    order = list(totals)
    return sorted(((slug, level, extra) for slug, (level, extra) in levels.items()),
                  key=lambda item: (-item[1], order.index(item[0])))

"""Generation step 4b: class paths (engine/class_paths.py) and the check of
planned prestige classes once a person's details are made.

The rules come from the database; the planning itself is pure Python.
"""
import re

from engine.class_features import features_at
from engine.class_paths import CheckCache, ClassInfo, plan_path
from engine.demographics import COMMUNITY_SIZE_NAMES
from engine.multiclass import class_totals
from engine.prestige import unmet
from engine.spellcasting import highest_castable
from rules.models import ClassType, Feat, Spell
from rules.weighting import prestige_weights

SNEAK_DICE = re.compile(r"\+(\d+)d6")
ALL_ALIGNMENTS = ("LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE")


def class_info(cls):
    """A rules.CharacterClass as engine/class_paths.ClassInfo."""
    rows = cls.progression or []
    sneak = {}
    for level in range(1, len(rows) + 1):
        for feature in features_at(rows, level, cls.features or []):
            if feature.get("slug") == "sneak-attack":
                match = SNEAK_DICE.search(feature["name"])
                sneak[level] = int(match.group(1)) if match else 1
    grants = cls.feat_grants or {}
    return ClassInfo(
        slug=cls.slug, type=cls.class_type, bab=cls.bab_progression,
        skills=list(cls.class_skills or ()), free=cls.free_class_skills or 0,
        points=cls.skill_points_per_level, casting=cls.spellcasting or None, rows=rows,
        allowed=list(cls.allowed_alignments or ()),
        martial="martial" in ((cls.equipment or {}).get("weapons") or ()),
        requirements=list(cls.requirements or ()), max_level=len(rows) or 20,
        fighter_bonus=[level for grant in grants.get("bonus", ()) if grant.get("from") == "fighter"
                       for level in grant["levels"]],
        wizard_bonus=[level for grant in grants.get("bonus", ()) if grant.get("from") == "wizard"
                      for level in grant["levels"]],
        sneak=sneak, next=dict(cls.next_classes or {}), priority=list(cls.ability_priority or ()))


class Planner:
    """Loads what planning needs once per settlement."""

    def __init__(self, settlement, classes):
        self.classes = {slug: class_info(cls) for slug, cls in classes.items()}
        self.feats = {feat.slug: {"prerequisites": feat.prerequisites, "types": feat.types,
                                  "fighter_bonus": feat.fighter_bonus}
                      for feat in Feat.objects.filter(is_active=True)}
        self.spell_lists = {}
        for slug, levels, school in Spell.objects.filter(is_active=True).values_list(
                "slug", "class_levels", "school"):
            for name, level in levels.items():
                self.spell_lists.setdefault(name, {})[slug] = (level, school)
        weights = prestige_weights(settlement.effective_parameters, settlement.tag_set)
        self.weights = {slug: weight for slug, weight in weights.items() if slug in self.classes}
        self.size_index = COMMUNITY_SIZE_NAMES.index(settlement.size_class)
        self.trade = settlement.effective_parameters.get("trade_access", 50)
        self.cache = CheckCache()

    def plan(self, rng, start, level, race):
        """(path, plan) of one person (engine/class_paths.plan_path)."""
        return plan_path(rng, start, level, self.classes, race, set(ALL_ALIGNMENTS), self.feats,
                         self.spell_lists, self.size_index, self.trade, self.weights, self.cache)

    def allowed_alignments(self, path, plan=None):
        """The alignments every class on the path allows (and its prestige
        classes need); empty: any."""
        allowed = set(ALL_ALIGNMENTS)
        for step in path:
            if self.classes[step["class"]].allowed:
                allowed &= set(self.classes[step["class"]].allowed)
        for _entry, _slug, needs in (plan or {}).get("entries", ()):
            allowed &= set(needs["alignments"])
        return [code for code in ALL_ALIGNMENTS if code in allowed]

    def missing(self, path, race, alignment, scores, details):
        """The requirements of the prestige classes on a path that a person
        with these details does not meet ([(slug, [needs])], empty: all met)."""
        totals = class_totals(path)
        state = self.state(path, race, alignment, scores, details)
        result = []
        for slug in totals:
            info = self.classes[slug]
            if info.type != ClassType.PRESTIGE:
                continue
            missing = unmet(state, info.requirements, info.allowed)
            if missing:
                result.append((slug, missing))
        return result

    def state(self, path, race, alignment, scores, details):
        """A person as engine/prestige.unmet sees them (compare
        world/class_path.requirement_state, which reads a stored person)."""
        from engine.multiclass import multiclass_bab
        from engine.prestige import casting_levels

        totals = class_totals(path)
        bab = multiclass_bab(totals, {slug: self.classes[slug].bab for slug in totals})
        sneak = sum(info.sneak.get(min(levels, max(info.sneak)), 0)
                    for slug, levels in totals.items() for info in [self.classes[slug]] if info.sneak)
        levels = casting_levels(totals, {slug: self.classes[slug].casting for slug in totals},
                                {slug: self.classes[slug].rows for slug in totals})
        by_list = {self.classes[slug].casting["list"]: (self.classes[slug], level)
                   for slug, (level, _extra) in levels.items()}
        magic = details["spellcasting"] or {}
        casting = []
        for entry in ([magic] if magic.get("list") else []) + list(magic.get("more") or ()):
            if entry["list"] not in by_list:
                continue
            info, level = by_list[entry["list"]]
            row = info.rows[min(level, len(info.rows)) - 1]
            highest = highest_castable(row, scores[info.casting["ability"]])
            spells = self.spell_lists.get(entry["list"], {})
            if info.casting.get("style") != "prepared":
                chosen = {slug for book in ("known", "spellbook")
                          for picked in (entry.get(book) or {}).values() for slug in picked}
                spells = {slug: spells[slug] for slug in chosen if slug in spells}
            casting.append({"kind": info.casting["kind"], "style": info.casting["style"],
                            "highest": highest, "spells": spells})
        return {
            "race": race, "alignment": alignment, "bab": bab, "skills": details["skills"],
            "feats": details["feats"],
            "feat_types": {slug: feat["types"] for slug, feat in self.feats.items()},
            "languages": details["languages"],
            "proficiencies": ["martial"] if any(self.classes[s].martial for s in totals) else [],
            "class_features": {"sneak-attack": sneak} if sneak else {}, "casting": casting,
        }

    def without_prestige(self, path):
        """The path with its prestige levels given back to the base classes
        (a planned prestige class that did not work out)."""
        from engine.class_paths import _return_class, merge

        bases = [step for step in path if self.classes[step["class"]].type != ClassType.PRESTIGE]
        levels = sum(step["levels"] for step in path) - sum(step["levels"] for step in bases)
        back = _return_class(bases, self.classes) or bases[0]["class"]
        return merge(bases + [{"class": back, "levels": levels}])


def blended_priority(start, target, needs=None):
    """Ability priority of a person aiming at a second class: mostly the
    starting class's, partly the target's (TARGET_SHARE); abilities that a
    requirement needs (needs: {ability: score}) come first."""
    order = start or ["str", "dex", "con", "int", "wis", "cha"]
    other = target or order
    rank = {ability: (1 - TARGET_SHARE) * order.index(ability) + TARGET_SHARE * other.index(ability)
            for ability in order}
    for ability in needs or ():
        rank[ability] = -1 + rank[ability] / 10
    return sorted(order, key=lambda ability: (rank[ability], order.index(ability)))


TARGET_SHARE = 0.35


def meet_ability_needs(scores, needs):
    """Swap scores so that the abilities a requirement needs reach their
    minimum where another ability has a score high enough: the lowest such
    score among the abilities nothing needs. Changes scores in place."""
    for ability, minimum in sorted(needs.items(), key=lambda pair: (-pair[1], pair[0])):
        if scores[ability] >= minimum:
            continue
        spare = [other for other in sorted(scores) if other not in needs and scores[other] >= minimum]
        if spare:
            other = min(spare, key=lambda name: (scores[name], name))
            scores[ability], scores[other] = scores[other], scores[ability]

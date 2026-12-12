"""Class features, feats and spells of generated people (generation step 12).

The rules come from the database (rules.CharacterClass, Feat, Spell, Deity,
Domain); the choices are made by the pure-Python engine modules
engine/class_features.py, engine/feats.py and engine/spellcasting.py.
"""
from engine.alignment import domain_allowed
from engine.class_features import features_at
from engine.effects import total_bonus
from engine.feats import CLASS_WEAPONS, DEFAULT_WEAPONS, TOUGHNESS_HP, Character, plan_feats
from engine.multiclass import (
    class_totals,
    combined_grants,
    multiclass_bab,
    spellcasting_levels,
    total_level,
)
from engine.rng import make_rng
from engine.spellcasting import (
    caster_level,
    choose_domains,
    spellbook,
    spells_known,
    spells_per_day,
)
from rules.models import Deity, Feat, Spell

# Class features that feat prerequisites ask for, and from which class level.
FEATURE_SOURCES = {
    "turn-undead": {"cleric": 1, "paladin": 4},
    "familiar": {"wizard": 1, "sorcerer": 1, "adept": 2},
    "wild-shape": {"druid": 5},
}


class Builder:
    """Loads the rules once and builds one person after another."""

    def __init__(self, classes, races):
        self.classes = classes
        self.feats = {
            feat.slug: {"prerequisites": feat.prerequisites, "fighter_bonus": feat.fighter_bonus,
                        "types": feat.types}
            for feat in Feat.objects.filter(is_active=True)
        }
        self.lists = {}
        for slug, school, subschool, descriptors, class_levels in Spell.objects.filter(
                is_active=True).values_list(
                "slug", "school", "subschool", "descriptors", "class_levels"):
            for class_slug, spell_level in class_levels.items():
                self.lists.setdefault(class_slug, {}).setdefault(spell_level, {})[slug] = (
                    school, subschool, tuple(descriptors))
        self.extra_feats = {
            slug: total_bonus([e for t in race.traits.all() for e in t.effects], "bonus_feats")
            for slug, race in races.items()
        }
        self.deities = {
            deity.slug: deity for deity in Deity.objects.prefetch_related("domains")
        }

    def build(self, seed, index, path, scores, skills, race_slug,
              profession=None, deity=None, alignment=None, required_feats=None,
              required_spells=()):
        """(class_features, feats, spellcasting, extra hit points) of one person.

        path: the class path ([{"class", "levels"}], engine/multiclass.py).
        The starting class chooses the feats a person likes; the grants of
        every class come at the character levels they were taken. Each class
        that casts spells gets its own spells, the one with the most levels
        first and the others under "more". required_feats and
        required_spells: what a planned prestige class needs
        (engine/class_paths.py, world/details.required_of)."""
        class_slug = path[0]["class"]
        level = total_level(path)
        totals = class_totals(path)
        features = []
        for slug, levels in totals.items():
            progression = self.classes[slug].progression
            if progression:
                features += [dict(f, **{"class": slug}) for f in
                             features_at(progression, levels, self.classes[slug].features)]

        def state_at(current):
            reached = class_totals(path, current)
            granted = {name for name, sources in FEATURE_SOURCES.items()
                       if any(levels >= sources.get(slug, 99) for slug, levels in reached.items())}
            return Character(
                class_slug, current, scores,
                multiclass_bab(reached, {slug: self.classes[slug].bab_progression for slug in reached}),
                {name: min(ranks, current + 3) for name, ranks in skills.items()},
                max((caster_level(level, self.classes[slug].spellcasting) + extra
                     for slug, level, extra in self._casting(reached)), default=0),
                granted, reached,
            )

        weapons = list(CLASS_WEAPONS.get(class_slug, DEFAULT_WEAPONS))
        deity_obj = self.deities.get(deity)
        if deity_obj and deity_obj.favored_weapon and class_slug in ("cleric", "paladin"):
            weapons = [deity_obj.favored_weapon.lower()]
        grants = (self.classes[class_slug].feat_grants or {}) if len(totals) == 1 else \
            combined_grants(path, {slug: self.classes[slug].feat_grants for slug in totals})
        feats = plan_feats(
            make_rng(seed, "feats", index), class_slug, level, self.feats, grants, state_at,
            {"skills": skills, "main_skill": profession.skills[0] if profession and profession.skills else None,
             "weapons": weapons},
            category=profession.category if profession else None,
            extra_first_level=self.extra_feats.get(race_slug, 0),
            required=required_feats,
        )
        extra_hp = TOUGHNESS_HP * sum(1 for feat in feats if feat["slug"] == "toughness")

        entries = []
        for number, (slug, class_level, extra) in enumerate(self._casting(totals)):
            rng = make_rng(seed, "spells", index) if number == 0 else make_rng(seed, "spells", index, slug)
            entry = self._spells(rng, self.classes[slug], class_level, scores, profession,
                                 deity_obj, alignment, extra, required_spells)
            if entry:
                entries.append(entry)
        spellcasting = dict(entries[0], **({"more": entries[1:]} if entries[1:] else {})) \
            if entries else {}
        return features, feats, spellcasting, extra_hp

    def _casting(self, totals):
        """[(class, spellcasting level, extra caster levels)], highest first."""
        return spellcasting_levels(
            totals, {slug: self.classes[slug].spellcasting for slug in totals},
            {slug: self.classes[slug].progression for slug in totals})

    def _spells(self, rng, character_class, level, scores, profession, deity_obj, alignment,
                extra=0, required=()):
        """The spells of one casting class at a (spellcasting) class level ({}
        if none yet). extra: caster levels from a prestige class."""
        config = character_class.spellcasting
        progression = character_class.progression
        if not config or not progression:
            return {}
        row = progression[min(level, len(progression)) - 1]
        ability = config["ability"]
        per_day = spells_per_day(row, scores[ability], config)
        if not per_day:
            return {}
        category = profession.category if profession else None
        spell_list = self.lists.get(config["list"], {})
        spellcasting = {
            "list": config["list"], "style": config["style"], "kind": config["kind"],
            "ability": ability, "caster_level": caster_level(level, config) + extra,
            "per_day": per_day,
        }
        strict = config["kind"] == "divine"  # no spells opposed to their alignment
        if config["style"] == "spontaneous":
            known = spells_known(rng, row, scores[ability], spell_list, category,
                                 alignment, strict)
            spellcasting["known"] = {str(k): v for k, v in known.items()}
        elif config["style"] == "spellbook":
            book = spellbook(rng, progression, level, scores[ability], spell_list,
                             category, alignment, strict)
            spellcasting["spellbook"] = {str(k): v for k, v in book.items()}
        self._add_required(spellcasting, config, spell_list, per_day, required)
        if config.get("domains") and deity_obj:
            available = [d.slug for d in deity_obj.domains.all()
                         if d.granted_power and domain_allowed(d.slug, alignment)]
            spellcasting["domains"] = choose_domains(rng, available, config["domains"])
        return spellcasting

    @staticmethod
    def _add_required(spellcasting, config, spell_list, per_day, required):
        """Put the spells a planned prestige class needs among those known or
        in the spellbook (if this class casts them at a level it can cast).
        A spontaneous caster gives up its last pick of that level for one."""
        key = {"spontaneous": "known", "spellbook": "spellbook"}.get(config["style"])
        if not key or not required:
            return
        castable = {row["level"] for row in per_day if row.get("count") or row["level"] == 0}
        book = spellcasting.setdefault(key, {})
        for slug in required:
            level = next((lvl for lvl, spells in spell_list.items() if slug in spells), None)
            if level is None or level not in castable:
                continue
            picked = book.setdefault(str(level), [])
            if slug in picked:
                continue
            free = [position for position, other in enumerate(picked) if other not in required]
            if key == "known" and free:
                picked[free[-1]] = slug
            elif key == "known" and picked:
                continue  # every pick of that level is needed already
            else:
                picked.append(slug)

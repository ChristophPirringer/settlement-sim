"""Class features, feats and spells of generated people (generation step 12).

The rules come from the database (rules.CharacterClass, Feat, Spell, Deity,
Domain); the choices are made by the pure-Python engine modules
engine/class_features.py, engine/feats.py and engine/spellcasting.py.
"""
from engine.alignment import domain_allowed
from engine.class_features import features_at
from engine.effects import total_bonus
from engine.feats import CLASS_WEAPONS, DEFAULT_WEAPONS, TOUGHNESS_HP, Character, plan_feats
from engine.progression import base_attack_bonus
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

    def build(self, seed, index, class_slug, level, scores, skills, race_slug,
              profession=None, deity=None, alignment=None):
        """(class_features, feats, spellcasting, extra hit points) of one person."""
        character_class = self.classes[class_slug]
        progression = character_class.progression
        features = features_at(progression, level, character_class.features) if progression else []

        def state_at(current):
            granted = {name for name, sources in FEATURE_SOURCES.items()
                       if current >= sources.get(class_slug, 99)}
            return Character(
                class_slug, current, scores,
                base_attack_bonus(current, character_class.bab_progression),
                {name: min(ranks, current + 3) for name, ranks in skills.items()},
                caster_level(current, character_class.spellcasting), granted,
            )

        weapons = list(CLASS_WEAPONS.get(class_slug, DEFAULT_WEAPONS))
        deity_obj = self.deities.get(deity)
        if deity_obj and deity_obj.favored_weapon and class_slug in ("cleric", "paladin"):
            weapons = [deity_obj.favored_weapon.lower()]
        feats = plan_feats(
            make_rng(seed, "feats", index), class_slug, level, self.feats,
            character_class.feat_grants or {}, state_at,
            {"skills": skills, "main_skill": profession.skills[0] if profession and profession.skills else None,
             "weapons": weapons},
            category=profession.category if profession else None,
            extra_first_level=self.extra_feats.get(race_slug, 0),
        )
        extra_hp = TOUGHNESS_HP * sum(1 for feat in feats if feat["slug"] == "toughness")

        spellcasting = {}
        config = character_class.spellcasting
        if config and progression:
            row = progression[level - 1]
            ability = config["ability"]
            per_day = spells_per_day(row, scores[ability], config)
            if per_day:
                rng = make_rng(seed, "spells", index)
                category = profession.category if profession else None
                spell_list = self.lists.get(config["list"], {})
                spellcasting = {
                    "list": config["list"], "style": config["style"], "kind": config["kind"],
                    "ability": ability, "caster_level": caster_level(level, config),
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
                if config.get("domains") and deity_obj:
                    available = [d.slug for d in deity_obj.domains.all()
                                 if d.granted_power and domain_allowed(d.slug, alignment)]
                    spellcasting["domains"] = choose_domains(rng, available, config["domains"])
        return features, feats, spellcasting, extra_hp


"""A person's details: skills, feats, spells, familiar, equipment, personal
items and languages (generation steps 11 to 14).

Generating a settlement stores these in full only for its notable people:
office holders, business owners and the people at the two highest levels
of each class (world/generation.py). Everyone else is stored without them
(Person.detailed False) and gets them the first time their character sheet
is opened (ensure_details). Each step has its own random stream per person
(seed and index), so a person's details are the same whenever they are
made, from the same stored inputs: race, sex, age group, class, level,
ability scores, profession, guild, faith, alignment, wealth, business
ownership and partner.
"""
from django.db import transaction

from engine.abilities import ABILITIES, modifier
from engine.effects import total_bonus
from engine.equipment import (
    RACE_WEAPON_TRAITS, choose_equipment, choose_personal_items, weapon_slug,
)
from engine.familiars import choose_familiar, familiar_master
from engine.guilds import with_guild_skill
from engine.languages import choose_languages
from engine.rng import make_rng
from engine.multiclass import class_totals
from engine.skills import allocate_skills
from rules.models import CharacterClass, Deity, Familiar, Item, PersonalItem, Profession, Race, Spell

from .character_build import Builder
from .class_path import path_class_skills, path_skill_points


def item_catalog():
    """The active SRD items for engine/equipment.py: {slug: {"name", "category",
    "cost_cp", "stats"}}."""
    return {
        item.slug: {"name": item.name, "category": item.category, "group": item.group,
                    "cost_cp": item.cost_cp, "weight_lb": item.weight_lb, "stats": item.stats or {}}
        for item in Item.objects.filter(is_active=True)
    }


def personal_item_catalog():
    """The active personal items: {slug: {"name", "base_weight", "conditions", "details"}}."""
    return {
        item.slug: {"name": item.name, "base_weight": item.base_weight,
                    "conditions": item.conditions or {}, "details": item.details or []}
        for item in PersonalItem.objects.filter(is_active=True)
    }


def prominent_languages(counts, dominant_slugs, races):
    """Languages of the prominent races (dominant, or at least 10% of the
    inhabitants): likelier picks for everyone."""
    total = sum(counts.values()) or 1
    return {
        language for slug, count in counts.items()
        if slug in dominant_slugs or count >= 0.1 * total
        for language in races[slug].languages or () if language != "Common"}


class DetailContext:
    """The rules data the detail steps need, loaded once for many people."""

    def __init__(self, settlement, counts=None, dominant_slugs=None, classes=None, races=None):
        from .previews import race_counts

        self.seed = settlement.seed
        self.tags = settlement.tag_set
        self.classes = classes or {c.slug: c for c in CharacterClass.objects.filter(is_active=True)}
        self.races = races or {race.slug: race for race in Race.objects.prefetch_related("traits")}
        if counts is None:
            counts, dominant_slugs = race_counts(settlement)
        self.prominent = prominent_languages(counts, dominant_slugs or (), self.races)
        self.builder = Builder(self.classes, self.races)
        self.race_skill_bonus = {
            slug: sum(total_bonus(trait.effects, "skill_points") for trait in race.traits.all())
            for slug, race in self.races.items()
        }
        self.race_weapons = {
            slug: [weapon for trait in race.traits.all() for weapon in RACE_WEAPON_TRAITS.get(trait.slug, ())]
            for slug, race in self.races.items()
        }
        self.familiars = {
            familiar.slug: {"improved": familiar.improved, "arcane_level": familiar.arcane_level,
                            "alignment": familiar.alignment, "weight": familiar.weight,
                            "boost_tags": familiar.boost_tags}
            for familiar in Familiar.objects.filter(is_active=True)
        }
        self.catalog = item_catalog()
        self.personal_catalog = personal_item_catalog()
        self.spell_levels = dict(Spell.objects.values_list("slug", "class_levels"))
        self.deities = {deity.slug: deity for deity in Deity.objects.all()}
        self._professions = {}

    def profession(self, slug):
        if not slug:
            return None
        if slug not in self._professions:
            self._professions[slug] = Profession.objects.filter(slug=slug).first()
        return self._professions[slug]

    def castable(self, magic):
        """The spells a caster can cast now: known or in the spellbook, else
        (prepared casters) the class list up to the highest level with slots."""
        if not magic:
            return []
        chosen = [s for key in ("known", "spellbook") for spells in (magic.get(key) or {}).values()
                  for s in spells]
        if chosen:
            return chosen
        highest = max((row["level"] for row in magic.get("per_day", ()) if row.get("count")), default=-1)
        return [slug for slug, levels in self.spell_levels.items()
                if (levels or {}).get(magic["list"], 99) <= highest]


def required_of(plan):
    """What a person's planned prestige classes need, for steering their
    details (engine/class_paths.py): (skills {name: (ranks, by)}, feats
    [{"slug", "choice", "by"}], spells [slugs], language or None). by is
    the character level of the entry."""
    skills, feats, spells, language = {}, [], [], None
    for entry, _slug, needs in (plan or {}).get("entries", ()):
        for name, ranks in needs["skills"].items():
            old = skills.get(name, (0, entry))
            skills[name] = (max(old[0], ranks), min(old[1], entry))
        feats += [dict(feat, by=entry) for feat in needs["feats"]]
        spells += [slug for slug in needs["spells"] if slug not in spells]
        language = language or needs.get("language")
    return skills, feats, spells, language


def person_details(ctx, base):
    """The details of one inhabitant.

    base: {"index", "race", "sex", "age_group", "class" (the starting class),
    "level" (the character level), "path" (the class path; the class alone
    if missing), "scores",
    "profession" (slug or None), "guild_skill", "deity" (slug or None),
    "alignment", "wealth", "owner", "marital" (status), "partner_name",
    "spouse_race", "plan" (planned prestige classes, or missing)}.
    Returns {"skills", "feats", "spellcasting", "extra_hp", "familiar",
    "equipment", "personal_items", "languages"}.
    """
    seed, index = ctx.seed, base["index"]
    character_class = ctx.classes[base["class"]]
    path = base.get("path") or [{"class": base["class"], "levels": base["level"]}]
    path_classes = {step["class"]: ctx.classes[step["class"]] for step in path}
    class_skills, free_class_skills = path_class_skills(path, path_classes)
    required_skills, required_feats, required_spells, required_language = required_of(base.get("plan"))
    race = ctx.races[base["race"]]
    scores = base["scores"]
    modifiers = {ability: modifier(scores[ability]) for ability in ABILITIES}
    profession = ctx.profession(base["profession"])
    guild_skill = base.get("guild_skill")

    # Step 11: skills (engine/skills.py). Class skill points plus Intelligence
    # (and the human bonus), spent mostly on the profession's skills, then on
    # the person's own interests, with personal noise.
    profession_skills = profession.skills if profession else ()
    skills = allocate_skills(
        make_rng(seed, "skills", index),
        path_skill_points(path, path_classes, modifiers["int"], ctx.race_skill_bonus[base["race"]]),
        class_skills,
        with_guild_skill(profession_skills, guild_skill) if guild_skill else profession_skills,
        modifiers,
        free_class_skills,
        guild_skill,
        required_skills or None,
    )

    # Step 12: class features, feats and spells (world/character_build.py).
    _features, feats, spellcasting, extra_hp = ctx.builder.build(
        seed, index, path, scores, skills, base["race"], profession,
        base["deity"], base["alignment"], required_feats or None, required_spells)

    # Step 12b: a familiar (engine/familiars.py).
    master = familiar_master(class_totals(path)) or (base["class"], base["level"])
    familiar = choose_familiar(
        make_rng(seed, "familiar", index), master[0], master[1], base["alignment"],
        {feat["slug"] for feat in feats}, ctx.tags, ctx.familiars) or ""

    # Step 14: equipment, personal items and languages (engine/equipment.py,
    # engine/languages.py). Wealth (step 13) is stored for everyone.
    deity = ctx.deities.get(base["deity"]) if base["deity"] else None
    profile = {
        "class": base["class"], "level": base["level"], "alignment": base["alignment"],
        "wealth_gp": base["wealth"], "owner": base["owner"],
        "size": race.size, "race": base["race"], "sex": base["sex"], "age_group": base["age_group"],
        "str_mod": modifiers["str"], "str_score": scores["str"], "dex_mod": modifiers["dex"],
        "category": profession.category if profession else "",
        "profession": profession.slug if profession else "",
        "profession_name": profession.name.lower() if profession else "",
        "skills": profession.skills if profession else [],
        "tools": profession.tools if profession else [],
        "deity": deity.name if deity else "",
        "deity_weapon": weapon_slug(deity.favored_weapon, ctx.catalog) if deity else None,
        "focus_weapons": [weapon_slug(f.get("choice"), ctx.catalog) for f in feats
                          if f["slug"] == "weapon-focus"],
        "race_weapons": ctx.race_weapons[base["race"]],
        "married": base["marital"] == "married",
        "widowed": base["marital"] == "widowed",
        "partner": base["partner_name"],
        "spellcaster": bool(spellcasting),
        "magic": {"kind": (spellcasting or {}).get("kind"), "castable": ctx.castable(spellcasting)},
        "key_ability": (character_class.ability_priority or [None])[0],
    }
    equipment = choose_equipment(
        make_rng(seed, "equipment", index), profile, character_class.equipment or {}, ctx.catalog)
    personal = choose_personal_items(make_rng(seed, "personal items", index), profile, ctx.personal_catalog)
    spouse_race = base.get("spouse_race")
    languages = choose_languages(
        make_rng(seed, "languages", index), race.languages or ["Common"], race.bonus_languages or [],
        modifiers["int"], base["class"],
        spouse=[language for language in ctx.races[spouse_race].languages or ()]
        if spouse_race and spouse_race != base["race"] and spouse_race in ctx.races else (),
        prominent=ctx.prominent)
    if required_language and required_language not in languages:
        # A prestige class needs it: it takes the place of the last bonus
        # language (the plan asks for Intelligence enough for one).
        own = set(race.languages or ["Common"])
        bonus = [position for position, name in enumerate(languages) if name not in own]
        if bonus:
            languages = list(languages)
            languages[bonus[-1]] = required_language
    return {"skills": skills, "feats": feats, "spellcasting": spellcasting, "extra_hp": extra_hp,
            "familiar": familiar, "equipment": equipment, "personal_items": personal,
            "languages": languages}


def base_of(person):
    """The stored inputs of a person's details (see person_details)."""
    from .models import MaritalStatus

    partner = person.partner
    guild_office = person.offices.filter(guild__isnull=False).select_related("guild").first()
    return {
        "index": person.index, "race": person.race.slug, "sex": person.sex,
        "age_group": person.age_group, "class": person.character_class.slug, "level": person.level,
        "path": person.class_path,
        "scores": {ability: getattr(person, f"{ability}_score") for ability in ABILITIES},
        "profession": person.profession.slug if person.profession_id else None,
        "guild_skill": guild_office.guild.skill if guild_office else None,
        "deity": person.deity.slug if person.deity_id else None,
        "alignment": person.alignment, "wealth": person.wealth_gp,
        "owner": person.owned_businesses.exists(),
        "marital": person.marital_status,
        "partner_name": partner.given_name if partner and person.marital_status in (
            MaritalStatus.MARRIED, MaritalStatus.COURTING) else None,
        "spouse_race": partner.race.slug if partner else None,
    }


DETAIL_FIELDS = ("skills", "feats", "spellcasting", "familiar", "equipment", "personal_items",
                 "languages")


def ensure_details(person, ctx=None):
    """Give an inhabitant stored without details their details, and save
    them. Returns True if it made them."""
    if person.detailed or not person.is_resident or person.character_class_id is None:
        return False
    active = ctx.classes if ctx else {c.slug for c in CharacterClass.objects.filter(is_active=True)}
    if any(step["class"] not in active for step in person.class_path):
        return False
    ctx = ctx or DetailContext(person.settlement)
    details = person_details(ctx, base_of(person))
    with transaction.atomic():
        for field in DETAIL_FIELDS:
            setattr(person, field, details[field])
        person.hit_points += details["extra_hp"]
        person.detailed = True
        person.save(update_fields=[*DETAIL_FIELDS, "hit_points", "detailed"])
    return True

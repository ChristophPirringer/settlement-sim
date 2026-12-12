"""Generating and storing the people of a settlement."""
import hashlib
import json
from collections import Counter

from django.db import connections, router, transaction
from django.utils.translation import gettext as _

from accounts.models import ability_method_for
from engine.abilities import ABILITIES, modifier, person_abilities
from engine.classes import (
    assign_classes,
    career_score,
    level_counts,
    match_levels,
    relative_age,
)
from engine.combat import roll_hit_points
from engine.employment import (
    COUNTRY_CLASSES,
    FARM_WORK,
    LABOUR,
    MILITARY_CLASSES,
    MILITARY_WORK,
    class_weights,
    country_work,
    guard_count,
    military_work,
    staff_businesses,
    staff_size,
)
from engine.effects import total_bonus
from engine.alignment import DEITY_BOUND_CLASSES, choose_alignment, compatible_deity
from engine.faiths import assign_faiths
from engine.families import age_group, inherit_family_names, plan_families
from engine.marriage import assign_marriages, life_position, mixed_marriage_weight
from engine.names import person_name
from engine.people import age_group_counts, age_group_order, person_traits, race_order
from engine.rng import make_rng
from engine.equipment import (
    RACE_WEAPON_TRAITS, choose_equipment, choose_personal_items, weapon_slug,
)
from engine.languages import choose_languages
from engine.wealth import roll_wealth
from engine.skills import allocate_skills, skill_points_by_level
from engine.familiars import choose_familiar
from engine.guilds import active_guilds, choose_masters, guild_of_types, with_guild_skill
from engine.resources import needs_and_surplus, price_rules
from engine.stock import business_fortune, stock_for
from engine.business_names import business_name
from rules.models import (
    BusinessType, CharacterClass, Deity, Familiar, Guild, Item, PersonalItem, Profession, Race, Role, RoleCategory, RulesSettings,
    Spell,
)
from engine.demographics import COMMUNITY_SIZES, community_size, size_minimum
from engine.roles import SIZES as ROLE_SIZES, assign_holders, effective_seats, seat_counts, successor_stops

from .character_build import Builder
from .models import Business, MaritalStatus, Office, Person, Presence, Settlement, StockEntry, Vacancy
from .previews import (
    business_rows, class_counts, faith_counts, highest_levels, holy_site_rows, race_counts, resource_catalog,
    settlement_resources,
)

# The role whose seats are one per guild (engine/guilds.py).
GUILDMASTER = "guildmaster"

# Settlements with more inhabitants cannot be generated yet. Larger ones need
# lazy generation, which comes later.
GENERATION_LIMIT = 10_000

# Raise this number whenever a change to the engine makes the people of
# existing settlements different. Their stored fingerprints then no longer
# match, and the page marks them as outdated.
GENERATION_VERSION = 27


class GenerationError(Exception):
    """People cannot be generated; the message is shown to the user."""


def settlement_fingerprint(settlement):
    """A hash of every input that changes the people (not of the name).

    This includes the owner's ability method. Race and class data (such as age
    brackets, naming profiles, level ratios or ability priorities) is not
    included: after editing those, generate the people again by hand.
    """
    data = {
        "version": GENERATION_VERSION,
        "seed": settlement.seed,
        "population": settlement.population,
        "parameters": settlement.effective_parameters,
        "tags": sorted(settlement.tags),
        "dominant": sorted(settlement.dominant_races.values_list("slug", flat=True)),
        "resources": sorted(settlement.chosen_resources.values_list("slug", flat=True)),
        "resources_only": settlement.resources_only,
        "ability_method": ability_method_for(settlement.owner),
    }
    text = json.dumps(data, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def people_status(settlement, people_count):
    """"none" (not generated), "current", or "outdated" (inputs changed since)."""
    if people_count == 0:
        return "none"
    if settlement.people_fingerprint == settlement_fingerprint(settlement):
        return "current"
    return "outdated"


def _set_links(model, field_name, pairs):
    """Sets one foreign key on many saved rows: [(row, target), ...].

    One plain UPDATE per row, sent together (executemany). Much faster than
    bulk_update, which builds one large CASE WHEN statement per batch. The
    table and column names come from the model, never from outside."""
    if not pairs:
        return
    connection = connections[router.db_for_write(model)]
    quote = connection.ops.quote_name
    column = model._meta.get_field(field_name).column
    sql = (f"UPDATE {quote(model._meta.db_table)} SET {quote(column)} = %s "
           f"WHERE {quote(model._meta.pk.column)} = %s")
    with connection.cursor() as cursor:
        cursor.executemany(sql, [(target.pk, row.pk) for row, target in pairs])


def generate_people(settlement):
    """Create the settlement's people, replacing any it already has.

    Returns the number of people created. Raises GenerationError if the
    settlement cannot be generated.
    """
    if settlement.population > GENERATION_LIMIT:
        raise GenerationError(
            _("Settlements above %(limit)s inhabitants cannot be generated yet.")
            % {"limit": GENERATION_LIMIT}
        )

    counts, dominant_slugs = race_counts(settlement)
    if not counts:
        raise GenerationError(_("Choose at least one dominant race first."))

    quotas = class_counts(settlement)
    if not quotas:
        raise GenerationError(_("No classes are available. Load the rules data first."))

    seed = settlement.seed
    parameters = settlement.effective_parameters
    races = {race.slug: race for race in Race.objects.filter(slug__in=counts).prefetch_related("traits")}
    ages = {
        slug: (race.adulthood_age, race.middle_age, race.old_age, race.venerable_age)
        for slug, race in races.items()
    }
    affinities = {slug: race.class_affinity for slug, race in races.items()}
    # The racial ability modifiers of each race: {"str": 2, "int": -2, ...}.
    racial = {
        slug: {ability: getattr(race, f"{ability}_mod") for ability in ABILITIES}
        for slug, race in races.items()
    }
    # The naming profiles of ALL races: a blended race (the half-elf) needs
    # the profiles of its parents, even if no parent lives in this settlement.
    profiles = {race.slug: race.naming for race in Race.objects.all() if race.naming}
    classes = {c.slug: c for c in CharacterClass.objects.filter(is_active=True)}

    # Step 1: one race and one age group per person. Both lists have exactly
    # the right numbers, shuffled independently of each other.
    race_slots = race_order(seed, counts)
    group_slots = age_group_order(seed, age_group_counts(seed, len(race_slots)))

    # Step 2: sex, age and name of every person.
    traits = []  # one tuple per person, in index order
    for index, slug in enumerate(race_slots):
        group = group_slots[index]
        sex, age = person_traits(seed, index, ages[slug], group)
        try:
            given, family = person_name(seed, index, slug, sex, profiles)
        except ValueError as error:
            raise GenerationError(
                _("The naming profile of %(race)s is broken: %(error)s")
                % {"race": races[slug].name, "error": error}
            )
        traits.append((slug, sex, group, age, given, family))

    # Step 3: classes. Every class gets exactly its quota.
    class_of = assign_classes(
        seed, [(index, t[0]) for index, t in enumerate(traits)], quotas, affinities
    )

    # Step 4: levels. Each class reaches up to its highest level (DMG: dice
    # plus the community modifier). Within each class the level counts are
    # exact; the older a person is (relative to their race), the higher the
    # level they tend to get, with prodigies and stalled careers as exceptions.
    tops = highest_levels(settlement)
    members_of = {}
    for index, class_slug in class_of.items():
        members_of.setdefault(class_slug, []).append(index)

    level_of = {}
    for class_slug, members in members_of.items():
        counts_by_level = level_counts(
            seed, class_slug, classes[class_slug].level_ratio, tops[class_slug], len(members)
        )
        scores = {}
        for index in members:
            slug, age = traits[index][0], traits[index][3]
            adulthood, venerable = ages[slug][0], ages[slug][3]
            scores[index] = career_score(seed, index, relative_age(age, adulthood, venerable))
        level_of.update(match_levels(scores, counts_by_level))

    # Step 5: ability scores, from the method the owner chose on the settings
    # page, the class, race, age and level.
    method = ability_method_for(settlement.owner)
    ability_scores = {}
    for index, (slug, sex, group, age, given, family) in enumerate(traits):
        character_class = classes[class_of[index]]
        ability_scores[index] = person_abilities(
            seed, index, method, character_class.class_type,
            character_class.ability_priority, racial[slug], group, level_of[index],
        )

    # Step 6: hit points, from the hit die, the level and the Constitution.
    hit_points = {
        index: roll_hit_points(
            seed, index, classes[class_of[index]].hit_die, level_of[index],
            modifier(ability_scores[index]["con"]),
        )
        for index in range(len(traits))
    }

    # Step 7: marital status and couples, married or courting, of mixed or the
    # same sex (engine/marriage.py). Ages are compared in human-equivalent
    # years, so an elf and a human of about the same stage of life can marry.
    # The intermarriage slider decides how often couples cross races.
    marital = assign_marriages(
        seed,
        [
            (index, sex, group, slug, life_position(age, ages[slug][0], ages[slug][3]))
            for index, (slug, sex, group, age, given, family) in enumerate(traits)
        ],
        mixed_marriage_weight(parameters["intermarriage"]),
    )

    # Step 8: families (engine/families.py). Parents among the inhabitants
    # where they fit, light records for children, relatives elsewhere and the
    # dead; the isolation slider decides how many grown children stay and how
    # many inhabitants came from elsewhere. Family names follow the lines of
    # the races.
    all_races = {race.slug: race for race in Race.objects.filter(is_active=True)}
    all_races.update(races)
    all_ages = {
        slug: (race.adulthood_age, race.middle_age, race.old_age, race.venerable_age)
        for slug, race in all_races.items()
    }
    families = plan_families(
        seed,
        [
            (index, slug, sex, age, marital[index][0], marital[index][1])
            for index, (slug, sex, group, age, given, family) in enumerate(traits)
        ],
        all_ages,
        isolation=parameters["isolation"],
        fertility={slug: race.fertility for slug, race in all_races.items()},
    )
    record_names = {}
    for index, presence, slug, sex, age, died in families.records:
        try:
            record_names[index] = person_name(seed, index, slug, sex, profiles)
        except ValueError as error:
            raise GenerationError(
                _("The naming profile of %(race)s is broken: %(error)s")
                % {"race": all_races[slug].name, "error": error}
            )
    race_of = {index: t[0] for index, t in enumerate(traits)}
    race_of.update({index: slug for index, _p, slug, *_rest in families.records})
    own_family = {index: t[5] for index, t in enumerate(traits)}
    own_family.update({index: names[1] for index, names in record_names.items()})
    birth_names, family_names = inherit_family_names(
        seed, families, own_family,
        {index: all_races[slug].family_name_line for index, slug in race_of.items()},
        {index: ability_scores[index]["cha"] if index in ability_scores else 10
         for index in race_of},
    )

    # Step 9: faith (engine/faiths.py). The settlement's followers per deity
    # (as on the settlement page) are spread over the inhabitants; adepts,
    # clerics and paladins always follow one; family and race pull together.
    faiths = faith_counts(settlement)
    deity_affinities = dict(Deity.objects.values_list("slug", "racial_affinity"))
    relatives = {}
    for index in range(len(traits)):
        related = [families.mother.get(index), families.father.get(index)]
        if marital[index][1] is not None:
            related.append(marital[index][1])
        relatives[index] = [other for other in related if other is not None and other < len(traits)]
    deity_alignment = dict(Deity.objects.values_list("slug", "alignment"))
    deity_of = assign_faiths(
        seed,
        [(index, traits[index][0], class_of[index], families.born[index])
         for index in range(len(traits))],
        faiths["counts"], deity_affinities, relatives,
        compatible=lambda class_slug, deity: compatible_deity(
            classes[class_slug].allowed_alignments, deity_alignment.get(deity),
            class_slug in DEITY_BOUND_CLASSES),
    )

    # Step 9b: alignment (engine/alignment.py). The class's rules (paladin
    # LG, monk lawful, ...) and, for clerics and paladins, one step from the
    # deity are fixed; within them race tendency, deity and noise decide.
    alignment_of = {
        index: choose_alignment(
            seed, index, classes[class_of[index]].allowed_alignments,
            races[traits[index][0]].alignment_tendency or None,
            deity_alignment.get(deity_of[index]),
            class_of[index] in DEITY_BOUND_CLASSES,
        )
        for index in range(len(traits))
    }

    # Step 10: jobs (engine/employment.py). The settlement's businesses and
    # holy sites (the same counts as on the settlement page) are staffed with
    # people of a fitting class, owners first; holy sites only with followers
    # of their deity. Commoners without a business job farm or labour,
    # warriors serve under arms; everyone else without a fitting job has no
    # profession.
    businesses, jobs, owners, profession_of, fortunes = plan_jobs(
        settlement, class_of, level_of, deity_of, faiths["counts"])
    professions = {
        p.slug: p for p in Profession.objects.filter(slug__in=set(profession_of.values()))
    }

    # Step 10b: guilds (engine/guilds.py). A trade with enough businesses
    # has a guild; its master is one of their owners and holds the guild's
    # skill as a second profession skill.
    guild_entries, guild_masters = plan_guilds(settlement, businesses, owners, fortunes, level_of, traits)
    guild_skill = {index: guild_entries[slug].skill for slug, index in guild_masters.items()
                   if index is not None}

    # Step 11: skills (engine/skills.py). Class skill points plus Intelligence
    # (and the human bonus), spent mostly on the profession's skills, then on
    # the person's own interests, with personal noise.
    race_skill_bonus = {
        slug: sum(total_bonus(trait.effects, "skill_points") for trait in race.traits.all())
        for slug, race in races.items()
    }
    skills_of = {}
    for index, (slug, sex, group, age, given, family) in enumerate(traits):
        character_class = classes[class_of[index]]
        modifiers = {ability: modifier(ability_scores[index][ability]) for ability in ABILITIES}
        profession = professions.get(profession_of.get(index))
        skills_of[index] = allocate_skills(
            make_rng(seed, "skills", index),
            skill_points_by_level(
                character_class.skill_points_per_level, modifiers["int"], level_of[index],
                race_skill_bonus[slug],
            ),
            character_class.class_skills,
            with_guild_skill(profession.skills if profession else (), guild_skill[index])
            if index in guild_skill else (profession.skills if profession else ()),
            modifiers,
            character_class.free_class_skills,
            guild_skill.get(index),
        )

    # Step 12: class features, feats and spells (world/character_build.py):
    # the class table's features up to the level; a feat at 1st level and
    # every third level plus class bonus feats, chosen by class, profession
    # and noise where the prerequisites are met; spells per day, spells known
    # (bard, sorcerer), a spellbook (wizard) and domains (cleric).
    builder = Builder(classes, races)
    built = {}
    for index, (slug, sex, group, age, given, family) in enumerate(traits):
        built[index] = builder.build(
            seed, index, class_of[index], level_of[index], ability_scores[index],
            skills_of[index], slug, professions.get(profession_of.get(index)), deity_of[index],
            alignment_of[index],
        )

    # Step 12b: familiars (engine/familiars.py): most wizards, sorcerers and
    # adepts (from 2nd level) have one; with the Improved Familiar feat an
    # improved familiar that fits their level and alignment. Its own random
    # stream per person.
    familiar_data = {
        familiar.slug: {"improved": familiar.improved, "arcane_level": familiar.arcane_level,
                        "alignment": familiar.alignment, "weight": familiar.weight,
                        "boost_tags": familiar.boost_tags}
        for familiar in Familiar.objects.filter(is_active=True)
    }
    settlement_tags = settlement.tag_set
    familiar_of = {}
    for index in range(len(traits)):
        slug = choose_familiar(
            make_rng(seed, "familiar", index), class_of[index], level_of[index], alignment_of[index],
            {feat["slug"] for feat in built[index][1]}, settlement_tags, familiar_data)
        if slug:
            familiar_of[index] = slug

    # Step 13: wealth (engine/wealth.py): the DMG NPC gear value of the
    # level, times the class's share, more for business owners, with
    # personal variation. Its own random stream per person.
    owner_indexes = set(owners.values())
    wealth_of = {
        index: roll_wealth(make_rng(seed, "wealth", index), level_of[index],
                           classes[class_of[index]].wealth_factor, index in owner_indexes)
        for index in range(len(traits))
    }

    deities = {deity.slug: deity for deity in Deity.objects.filter(
        slug__in={d for d in deity_of.values() if d} | {deity for _t, deity in businesses.values() if deity})}

    # Step 14: equipment and personal items (engine/equipment.py): clothes,
    # the class kit and the job's tools, weapons and armor the class can use,
    # and more as money allows; then one to three personal items without a
    # price. Own random streams per person.
    catalog = item_catalog()
    personal_catalog = personal_item_catalog()
    race_weapons = {
        slug: [weapon for trait in race.traits.all() for weapon in RACE_WEAPON_TRAITS.get(trait.slug, ())]
        for slug, race in races.items()
    }

    spell_levels = dict(Spell.objects.values_list("slug", "class_levels"))

    def castable(magic):
        """The spells a caster can cast now: known or in the spellbook, else
        (prepared casters) the class list up to the highest level with slots."""
        if not magic:
            return []
        chosen = [s for key in ("known", "spellbook") for spells in (magic.get(key) or {}).values()
                  for s in spells]
        if chosen:
            return chosen
        highest = max((row["level"] for row in magic.get("per_day", ()) if row.get("count")), default=-1)
        return [slug for slug, levels in spell_levels.items()
                if (levels or {}).get(magic["list"], 99) <= highest]

    def given_name(index):
        if index is None:
            return None
        return traits[index][4] if index < len(traits) else record_names[index][0]

    equipment_of, personal_of, languages_of = {}, {}, {}
    # Languages: those of the prominent races (dominant, or at least 10% of
    # the inhabitants) and of a spouse of another race are likelier picks.
    total = sum(counts.values())
    prominent_languages = {
        language for slug, count in counts.items()
        if slug in dominant_slugs or count >= 0.1 * total
        for language in races[slug].languages or () if language != "Common"}
    spouse_race = {index: traits[other][0] for index in range(len(traits))
                   for other in [marital[index][1]] if other is not None}
    record_race = {record[0]: record[2] for record in families.records}
    for index, late in families.late_spouse.items():
        if index < len(traits) and late in record_race:
            spouse_race.setdefault(index, record_race[late])
    for index, (slug, sex, group, age, given, family) in enumerate(traits):
        character_class = classes[class_of[index]]
        profession = professions.get(profession_of.get(index))
        deity = deities.get(deity_of[index])
        profile = {
            "class": class_of[index], "level": level_of[index], "alignment": alignment_of[index],
            "wealth_gp": wealth_of[index], "owner": index in owner_indexes,
            "size": races[slug].size, "race": slug, "sex": sex, "age_group": group,
            "str_mod": modifier(ability_scores[index]["str"]),
            "str_score": ability_scores[index]["str"],
            "dex_mod": modifier(ability_scores[index]["dex"]),
            "category": profession.category if profession else "",
            "profession": profession.slug if profession else "",
            "profession_name": profession.name.lower() if profession else "",
            "skills": profession.skills if profession else [],
            "tools": profession.tools if profession else [],
            "deity": deity.name if deity else "",
            "deity_weapon": weapon_slug(deity.favored_weapon, catalog) if deity else None,
            "focus_weapons": [weapon_slug(f.get("choice"), catalog) for f in built[index][1]
                              if f["slug"] == "weapon-focus"],
            "race_weapons": race_weapons[slug],
            "married": marital[index][0] == MaritalStatus.MARRIED,
            "widowed": marital[index][0] == MaritalStatus.WIDOWED,
            "partner": given_name(marital[index][1]),
            "spellcaster": bool(built[index][2]),
            "magic": {"kind": (built[index][2] or {}).get("kind"),
                      "castable": castable(built[index][2])},
            "key_ability": (character_class.ability_priority or [None])[0],
        }
        equipment_of[index] = choose_equipment(
            make_rng(seed, "equipment", index), profile, character_class.equipment or {}, catalog)
        personal_of[index] = choose_personal_items(
            make_rng(seed, "personal items", index), profile, personal_catalog)
        languages_of[index] = choose_languages(
            make_rng(seed, "languages", index), races[slug].languages or ["Common"],
            races[slug].bonus_languages or [], modifier(ability_scores[index]["int"]), class_of[index],
            spouse=[language for language in all_races[spouse_race[index]].languages or ()
                    if spouse_race.get(index, slug) != slug] if index in spouse_race else (),
            prominent=prominent_languages)

    # Step 15: settlement roles (engine/roles.py): the offices of the
    # settlement's size, and who holds them.
    owned_types = {}
    for (type_slug, _number), owner_index in owners.items():
        owned_types.setdefault(owner_index, set()).add(type_slug)
    candidates = {
        index: {
            "class": class_of[index], "level": level_of[index],
            "profession": profession_of.get(index),
            "profession_category": professions[profession_of[index]].category
            if profession_of.get(index) in professions else None,
            "owns": owned_types.get(index, set()),
            "works": jobs[index][0][0] if index in jobs else None,
            "age_group": traits[index][2], "wealth": wealth_of[index], "deity": bool(deity_of[index]),
        }
        for index in range(len(traits))
    }
    recent_deaths = [record[0] for record in families.records
                     if record[1] == Presence.DECEASED and record[5] is not None and record[5] <= 2
                     and record[4] >= 30]
    office_seats, role_entries = plan_roles(
        settlement, parameters, businesses, candidates, recent_deaths, guild_masters)

    # The records to store: inhabitants first, then the light records.
    fields = {}
    for index, (slug, sex, group, age, given, family) in enumerate(traits):
        fields[index] = dict(
            index=index, race=races[slug], presence=Presence.RESIDENT,
            profession=professions.get(profession_of.get(index)),
            sex=sex, age_group=group, age=age,
            given_name=given, family_name=family_names[index],
            birth_family_name=birth_names[index],
            character_class=classes[class_of[index]], level=level_of[index],
            hit_points=hit_points[index] + built[index][3],
            wealth_gp=wealth_of[index],
            equipment=equipment_of[index], personal_items=personal_of[index],
            languages=languages_of[index],
            marital_status=marital[index][0],
            deity=deities.get(deity_of[index]), alignment=alignment_of[index],
            skills=skills_of[index],
            class_features=built[index][0], feats=built[index][1], spellcasting=built[index][2],
            familiar=familiar_of.get(index, ""),
            **{f"{ability}_score": ability_scores[index][ability] for ability in ABILITIES},
        )
    married = {index for couple in families.couples for index in couple}
    for index, presence, slug, sex, age, died in families.records:
        fields[index] = dict(
            index=index, race=all_races[slug], presence=presence,
            sex=sex, age_group=age_group(age, all_ages[slug]), age=age, died_years_ago=died,
            given_name=record_names[index][0], family_name=family_names[index],
            birth_family_name=birth_names[index],
            character_class=None, level=0,
            marital_status=MaritalStatus.MARRIED if index in married else MaritalStatus.SINGLE,
        )

    # Parents are stored before their children (each generation in one go),
    # so the parent links can be set right away.
    depth = {}
    for index in sorted(fields, key=lambda i: (-families.born[i], i)):
        parents = [families.mother.get(index), families.father.get(index)]
        depth[index] = 1 + max((depth[p] for p in parents if p is not None), default=-1)
    generations = {}
    for index, level in depth.items():
        generations.setdefault(level, []).append(index)

    fingerprint = settlement_fingerprint(settlement)
    # atomic: if anything fails halfway, the old people are still there.
    with transaction.atomic():
        settlement.offices.all().delete()
        settlement.businesses.all().delete()
        Person.records.filter(settlement=settlement).delete()
        stored = {}
        new_businesses = []
        names = plan_business_names(settlement, businesses, owners, fields, families)
        for key, (business_type, deity) in businesses.items():
            business = Business(settlement=settlement, business_type=business_type,
                                number=key[1], deity=deities.get(deity), name=names.get(key, ""),
                                fortune=fortunes.get(key, 0))
            stored[key] = business
            new_businesses.append(business)
        Business.objects.bulk_create(new_businesses, batch_size=1000)
        # Step 16: what each business has for sale (engine/stock.py).
        stock = plan_stock(settlement, parameters, businesses, fortunes, catalog)
        item_ids = dict(Item.objects.filter(slug__in={r["item"] for rows in stock.values()
                                                      for r in rows if r["item"]}).values_list("slug", "id"))
        StockEntry.objects.bulk_create([
            StockEntry(business=stored[key], position=position, item_id=item_ids.get(row["item"]),
                       **{field: row[field] for field in STOCK_FIELDS})
            for key, rows in stock.items() for position, row in enumerate(rows)
        ], batch_size=2000)

        saved = {}
        for level in sorted(generations):
            batch = []
            for index in sorted(generations[level]):
                person = Person(
                    settlement=settlement,
                    mother=saved.get(families.mother.get(index)),
                    father=saved.get(families.father.get(index)),
                    workplace=stored[jobs[index][0]] if index in jobs else None,
                    **fields[index],
                )
                saved[index] = person
                batch.append(person)
            Person.records.bulk_create(batch, batch_size=1000)

        # Partner links go both ways, so they need both ids: a second pass.
        # A widowed person's partner is their late spouse.
        partner_of = {index: marital[index][1] for index in range(len(traits))
                      if marital[index][1] is not None}
        for index, spouse in families.late_spouse.items():
            partner_of[index], partner_of[spouse] = spouse, index
        for wife, husband in families.couples:
            partner_of[wife], partner_of[husband] = husband, wife
        for index, other in partner_of.items():
            saved[index].partner = saved[other]
        _set_links(Person, "partner", [(saved[i], saved[o]) for i, o in partner_of.items()])

        for key, owner_index in owners.items():
            stored[key].owner = saved[owner_index]
        _set_links(Business, "owner", [(stored[key], saved[o]) for key, o in owners.items()])

        Office.objects.bulk_create([
            Office(settlement=settlement, role=role_entries[slug], seat=seat,
                   holder=saved.get(holder), vacancy=vacancy, predecessor=saved.get(predecessor))
            for slug, seat, holder, vacancy, predecessor in office_seats
        ] + [
            # One Guildmaster seat per guild.
            Office(settlement=settlement, role=role_entries[GUILDMASTER], seat=seat,
                   holder=saved.get(master), guild=guild_entries[slug],
                   vacancy="" if master is not None else Vacancy.UNFILLED)
            for seat, (slug, master) in enumerate(guild_masters.items(), 1)
            if GUILDMASTER in role_entries
        ], batch_size=1000)

        # update() instead of save(), so "last changed" does not move.
        Settlement.objects.filter(pk=settlement.pk).update(people_fingerprint=fingerprint)
    settlement.people_fingerprint = fingerprint
    return len(traits)


def plan_business_names(settlement, businesses, owners, fields, families):
    """{key: name} for the businesses whose type has names
    (engine/business_names.py). Drawn in a fixed order, each with its own
    generator; a name already used in the settlement is drawn again."""
    size = community_size(settlement.population)
    tags = settlement.tag_set
    children = {}
    for child, parent in [*families.mother.items(), *families.father.items()]:
        if parent is not None:
            children.setdefault(parent, []).append(child)
    surnames = sorted({f["family_name"] for f in fields.values() if f.get("family_name")})
    taken, names = set(), {}
    for key in sorted(businesses):
        business_type = businesses[key][0]
        if not business_type.naming:
            continue
        owner = None
        if key in owners:
            person = fields[owners[key]]
            kids = [fields[c] for c in children.get(owners[key], []) if c in fields]
            owner = {"given": person["given_name"], "family": person["family_name"],
                     "sons": any(k["sex"] == "male" and k["age_group"] != "child" for k in kids),
                     "daughters": any(k["sex"] == "female" and k["age_group"] != "child" for k in kids),
                     "widow": person["sex"] == "female" and person["marital_status"] == MaritalStatus.WIDOWED,
                     "old": person["age_group"] in ("old", "venerable")}
        name = business_name(make_rng(settlement.seed, "business name", *key), business_type.naming, size,
                             tags, owner, surnames, taken)
        if name:
            taken.add(name.lower())
            names[key] = name
    return names


STOCK_FIELDS = ("name", "description", "tier", "kind", "unit", "price_cp", "quantity", "skill", "dc", "masterwork",
                "origin")


def plan_stock(settlement, parameters, businesses, fortunes, catalog):
    """The stock of every business (engine/stock.py): {key: rows}. Each
    business has its own random generator, so one business's stock does not
    move when another changes."""
    size = community_size(settlement.population)
    prices = stock_price_rules(settlement, parameters, businesses)
    stock = {}
    for key, (business_type, _deity) in businesses.items():
        stock[key] = stock_for(make_rng(settlement.seed, "stock", *key), business_type.stock or [], catalog, size,
                               parameters["wealth"], parameters["magic"], fortunes.get(key, 0), prices)
    return stock


def stock_price_rules(settlement, parameters, businesses):
    """The price rules of the settlement's local and imported resources
    (engine/resources.py), scaled by the rules setting."""
    catalog = resource_catalog()
    local = settlement_resources(settlement, catalog)
    counts = Counter(business_type.slug for business_type, _deity in businesses.values())
    needs, _surplus = needs_and_surplus(local, catalog, counts, settlement.population)
    strength = RulesSettings.current().resource_price_strength
    return price_rules(local, needs, catalog, strength, parameters["trade_access"])


def plan_guilds(settlement, businesses, owners, fortunes, level_of, traits):
    """The settlement's guilds and their masters (engine/guilds.py).

    Returns (entries, masters): entries {slug: rules.Guild} of every active
    guild, masters {guild slug: person index or None} in catalogue order."""
    entries = {g.slug: g for g in Guild.objects.filter(is_active=True).order_by("slug")}
    catalog = {slug: {"businesses": g.businesses, "minimum": g.minimum} for slug, g in entries.items()}
    counts = Counter(type_slug for type_slug, _number in businesses)
    active = active_guilds(catalog, counts, community_size(settlement.population))
    of_type = guild_of_types(catalog, active)
    owned = {}
    for key, owner_index in sorted(owners.items()):
        if key[0] in of_type:
            owned.setdefault(of_type[key[0]], []).append((owner_index, fortunes.get(key, 0)))
    candidates = {index: {"level": level_of[index], "age_group": traits[index][2]}
                  for pairs in owned.values() for index, _fortune in pairs}
    masters = choose_masters(make_rng(settlement.seed, "guildmasters"), catalog, active, owned, candidates)
    return {slug: entries[slug] for slug in active}, masters


def plan_roles(settlement, parameters, businesses, candidates, recent_deaths=(), guild_masters=None):
    """The offices of a settlement (engine/roles.py).

    Returns (seats, roles): seats as assign_holders gives them, roles
    {slug: Role}.
    """
    size_name = community_size(settlement.population)
    size = ROLE_SIZES[size_name]
    low = size_minimum(size_name)
    limits = dict((name, limit) for limit, name in COMMUNITY_SIZES)
    high = limits.get(size_name, low * 4)
    position = max(0.0, min(1.0, (settlement.population - low) / max(1, high - low)))
    order = {category: n for n, category in enumerate(RoleCategory.values)}
    entries = {role.slug: role for role in Role.objects.filter(is_active=True)}
    stops = successor_stops([{"slug": r.slug, "seats": r.seats, "successor": r.successor}
                             for r in entries.values()])
    spans = {slug: effective_seats(r.seats, size, stops.get(slug)) for slug, r in entries.items()}
    roles = sorted(
        ({"slug": r.slug, "span": spans[r.slug][:2], "npc_classes": r.npc_classes, "pc_classes": r.pc_classes,
          "professions": r.professions, "profession_categories": r.profession_categories,
          "businesses": r.businesses, "requires_business": r.requires_business,
          "qualities": r.qualities, "rules": r.rules, "category": r.category, "importance": r.importance}
         for r in entries.values() if spans[r.slug]),
        # Roles tied to a workplace first (the miller should be the Miller
        # before other offices take him); then section by section, within
        # one the leading figures first, then those every settlement has,
        # single seats before councils.
        key=lambda r: (not r["requires_business"], order.get(r["category"], 99), r["importance"],
                       r["span"][0] == 0, r["span"][1], r["slug"]))
    business_counts = {}
    for type_slug, _number in businesses:
        business_counts[type_slug] = business_counts.get(type_slug, 0) + 1
    seed = settlement.seed
    counts = seat_counts(make_rng(seed, "role seats"), roles, size, position, parameters,
                         set(settlement.tags or ()), business_counts)
    # Guildmasters are chosen with the guilds (plan_guilds), one seat per
    # guild; they count as holding a role already.
    counts.pop(GUILDMASTER, None)
    taken = [index for index in (guild_masters or {}).values() if index is not None]
    seats = assign_holders(make_rng(seed, "role holders"), roles, counts, candidates, size, recent_deaths,
                           taken)
    return seats, entries


def plan_jobs(settlement, class_of, level_of, deity_of=None, followers=None):
    """Which businesses and holy sites the settlement has and who works where.

    class_of, level_of: dicts of person index -> class slug / level.
    deity_of:  dict of person index -> deity slug or None (default: nobody).
    followers: dict of deity slug -> followers, for the holy sites (default:
               the settlement's faiths, world/previews.py).
    Returns (businesses, jobs, owners, profession_of, fortunes):
      businesses:    dict of (type slug, number) -> (BusinessType, deity slug
                     or None), one per business;
      jobs:          dict of person index -> ((type slug, number), profession slug);
      owners:        dict of (type slug, number) -> person index;
      profession_of: dict of person index -> profession slug;
      fortunes:      dict of (type slug, number) -> fortune (engine/stock.py).
    Businesses that deal in valuables (BusinessType.guards) get guards on
    top of their staff: more for one doing well and in a wealthy settlement.
    """
    seed = settlement.seed
    deity_of = deity_of or {}
    rows, _ = business_rows(settlement)
    rows = [dict(row, deity=None) for row in rows]
    rows += holy_site_rows(settlement, followers)
    types = {
        business_type.slug: business_type
        for business_type in BusinessType.objects.filter(
            slug__in=[row["slug"] for row in rows]
        ).select_related("owner_profession").prefetch_related("professions")
    }

    # Religiosity moves the staff of holy sites towards clerics: twice the
    # cleric weight at 100, half at 0 (and the other way round for commoners).
    shift = 2 ** ((settlement.effective_parameters["religiosity"] - 50) / 50)

    businesses = {}
    staffing = []
    weights = {}
    numbers = {}
    # How well each business does (engine/stock.py), from its planned staff;
    # it decides the number of guards and, later, the stock.
    fortunes = {}
    guards = {}
    wealth = settlement.effective_parameters["wealth"]
    guard_professions = {p.slug: p for p in Profession.objects.filter(
        slug__in={(t.guards or {}).get("profession", "guard") for t in types.values() if t.guards})}
    for profession in guard_professions.values():
        weights[profession.slug] = (profession.category,
                                    dict(class_weights(profession.category, profession.class_weights)))
    for row in rows:
        business_type = types[row["slug"]]
        listed = sorted(business_type.professions.all(), key=lambda p: p.slug)
        owner = business_type.owner_profession or (listed[0] if listed else None)
        for profession in [*listed, *([owner] if owner else [])]:
            if profession.slug in weights:
                continue
            profession_weights = dict(class_weights(profession.category, profession.class_weights))
            if business_type.holy_site:
                if "cleric" in profession_weights:
                    profession_weights["cleric"] *= shift
                if "commoner" in profession_weights:
                    profession_weights["commoner"] /= shift
            weights[profession.slug] = (profession.category, profession_weights)
        for _ in range(row["count"]):
            numbers[business_type.slug] = numbers.get(business_type.slug, 0) + 1
            key = (business_type.slug, numbers[business_type.slug])
            businesses[key] = (business_type, row["deity"])
            if owner is None:
                continue  # a business type without professions has no staff
            low, high = business_type.staff
            size = staff_size(seed, key, low, high)
            staffing_share = 0.5 if high == low else (size - low) / (high - low)
            fortunes[key] = business_fortune(make_rng(seed, "fortune", *key), wealth, staffing_share)
            entry = (key, owner.slug, [p.slug for p in listed] or [owner.slug], size)
            staffing.append((*entry, row["deity"]) if row["deity"] else entry)
            plan = business_type.guards or {}
            profession = plan.get("profession", "guard")
            if plan and profession in guard_professions:
                count = guard_count(make_rng(seed, "guards", *key), plan["count"], fortunes[key], wealth)
                if count:
                    guards[key] = (profession, count)

    people = [(index, class_of[index], level_of[index], deity_of.get(index)) for index in class_of]
    jobs, owners = staff_businesses(seed, staffing, people, weights, guards)

    profession_of = {index: profession for index, (_, profession) in jobs.items()}
    country = set(FARM_WORK) | {LABOUR}
    if Profession.objects.filter(slug__in=country).count() == len(country):
        size = settlement.size_class
        for index, class_slug in class_of.items():
            if index not in jobs and class_slug in COUNTRY_CLASSES:
                profession_of[index] = country_work(seed, index, size)
    if Profession.objects.filter(slug__in=MILITARY_WORK).count() == len(MILITARY_WORK):
        militarization = settlement.effective_parameters["militarization"]
        for index, class_slug in class_of.items():
            if index not in jobs and class_slug in MILITARY_CLASSES:
                profession_of[index] = military_work(seed, index, militarization)
    return businesses, jobs, owners, profession_of, fortunes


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

"""Generating and storing the people of a settlement."""
import hashlib
import json
from collections import Counter

from django.conf import settings as django_settings
from django.db import connections, router, transaction
from django.utils.translation import gettext as _

from engine.abilities import ABILITIES, modifier, person_abilities
from engine.classes import (
    assign_classes,
    career_score,
    level_counts,
    match_levels,
    relative_age,
)
from engine.combat import roll_hit_points
from engine.multiclass import class_totals, hit_dice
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
from engine.alignment import DEITY_BOUND_CLASSES, choose_alignment, compatible_deity
from engine.faiths import assign_faiths
from engine.families import age_group, inherit_family_names, plan_families
from engine.marriage import assign_marriages, life_position, mixed_marriage_weight
from engine.names import person_name
from engine.people import age_group_counts, age_group_order, person_traits, race_order
from engine.personality import choose_personality
from engine.rng import make_rng
from engine.wealth import roll_wealth
from engine.households import form_households, place_households
from engine.guilds import active_guilds, choose_masters, guild_of_types
from engine.resources import needs_and_surplus, price_rules
from engine.race_buildings import stage_naming
from engine.spellcasting import caster_level, highest_castable
from engine.stock import business_fortune, business_standing, stock_for
from engine.business_names import business_name
from rules.models import (
    BusinessType, CharacterClass, Deity, Guild, Item, PersonalityType, Profession, Race, Role, RoleCategory,
    RulesSettings, Spell,
)
from engine.demographics import COMMUNITY_SIZES, community_size, size_minimum
from engine.roles import SIZES as ROLE_SIZES, assign_holders, effective_seats, seat_counts, successor_stops

from .class_planning import Planner, blended_priority, meet_ability_needs
from .details import DETAIL_FIELDS, DetailContext, person_details
from .districts import place_rows, store_districts
from .relationships import make_relationships, society
from .hooks import reset_hooks
from .outbreaks import reset_outbreaks
from .organizations import store as store_organizations
from .marks import refresh as refresh_marks, settle as settle_marks
from .models import (
    Business, District, MaritalStatus, MarkKind, Office, Person, Presence, Settlement, StockEntry, Vacancy,
    stored_spellcasting,
)
from .previews import (
    business_rows, class_counts, faith_counts, highest_levels, holy_site_rows, race_counts, race_stages, resource_catalog,
    settlement_resources,
)

# The role whose seats are one per guild (engine/guilds.py).
GUILDMASTER = "guildmaster"

# Settlements with more inhabitants cannot be generated yet. Larger ones need
# lazy generation, which comes later.
GENERATION_LIMIT = 10_000       # above it (large cities and up) people are made in the background
GENERATION_MAX = 120_000        # no settlement larger than this has its people generated
SAVE_BATCH = 1000               # people stored per batch

# Raise this number whenever a change to the engine makes the people of
# existing settlements different. Their stored fingerprints then no longer
# match, and the page marks them as outdated.
GENERATION_VERSION = 39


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
        "ability_method": RulesSettings.current().ability_method,
    }
    if settlement.layout_options:
        # Only when chosen, so settlements without choices keep their prints.
        data["layout_options"] = settlement.layout_options
    if settlement.criminal_groups:  # the same
        data["criminal_groups"] = True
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
    """Sets one foreign key on many saved rows: [(row id, target id), ...].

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
        cursor.executemany(sql, [(target, row) for row, target in pairs])


def generate_people(settlement, progress=None):
    """Create the settlement's people, replacing any it already has.

    Returns the number of people created. Raises GenerationError if the
    settlement cannot be generated. progress: called as progress(share
    done 0..1, what is being done) along the way (the progress view).
    """
    def report(share, text):
        if progress:
            progress(round(share, 3), str(text))

    if settlement.population > GENERATION_MAX:
        raise GenerationError(
            _("Settlements above %(limit)s inhabitants cannot be generated yet.")
            % {"limit": GENERATION_MAX}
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

    report(0.02, _("Names, ages and races"))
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

    report(0.12, _("Classes and levels"))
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

    # Step 4b: class paths (engine/class_paths.py, world/class_planning.py).
    # The class and level above stay the starting class and the character
    # level; some people took levels in a second base class or a prestige
    # class on the way, planned backwards from its requirements.
    planner = Planner(settlement, classes)
    path_of, plan_of = {}, {}
    for index in sorted(class_of):
        path_of[index], plan = planner.plan(
            make_rng(seed, "class path", index), class_of[index], level_of[index], traits[index][0])
        if plan:
            plan_of[index] = plan
    # The class each multiclass person aims at shapes their abilities too.
    aim_of = {index: (plan_of[index]["entries"][0][1] if index in plan_of else path[1]["class"])
              for index, path in path_of.items() if len(path) > 1}

    report(0.2, _("Ability scores and hit points"))
    # Step 5: ability scores, from the method of the rules settings, the
    # class, race, age and level.
    method = RulesSettings.current().ability_method
    ability_scores = {}
    for index, (slug, sex, group, age, given, family) in enumerate(traits):
        character_class = classes[class_of[index]]
        priority = character_class.ability_priority
        needs = {}
        if index in aim_of:
            for _entry, _slug, entry_needs in (plan_of.get(index) or {}).get("entries", ()):
                needs.update(entry_needs["abilities"])
            priority = blended_priority(priority, classes[aim_of[index]].ability_priority, needs)
        ability_scores[index] = person_abilities(
            seed, index, method, character_class.class_type,
            priority, racial[slug], group, level_of[index],
        )
        if needs:
            meet_ability_needs(ability_scores[index], needs)

    # Step 6: hit points, from the hit die of each level and the Constitution.
    die_of = {slug: cls.hit_die for slug, cls in classes.items()}

    def hit_points_of(index):
        return roll_hit_points(seed, index, hit_dice(path_of[index], die_of), level_of[index],
                               modifier(ability_scores[index]["con"]))

    hit_points = {index: hit_points_of(index) for index in range(len(traits))}

    report(0.27, _("Couples and families"))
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

    report(0.42, _("Faith and alignment"))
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
    # A multiclass person counts with all their classes: the alignments
    # they all allow (and their prestige classes need).
    allowed_of = {index: planner.allowed_alignments(path_of[index], plan_of.get(index))
                  for index in aim_of}
    class_key = {index: tuple(dict.fromkeys(step["class"] for step in path_of[index]))
                 if index in aim_of else class_of[index] for index in range(len(traits))}

    def allowed_and_bound(key):
        slugs = key if isinstance(key, tuple) else (key,)
        allowed = (planner.allowed_alignments([{"class": s, "levels": 1} for s in slugs])
                   if len(slugs) > 1 else classes[key].allowed_alignments)
        return allowed, any(slug in DEITY_BOUND_CLASSES for slug in slugs)

    deity_of = assign_faiths(
        seed,
        [(index, traits[index][0], class_key[index], families.born[index])
         for index in range(len(traits))],
        faiths["counts"], deity_affinities, relatives,
        compatible=lambda key, deity: compatible_deity(
            allowed_and_bound(key)[0], deity_alignment.get(deity), allowed_and_bound(key)[1]),
    )

    # Step 9b: alignment (engine/alignment.py). The class's rules (paladin
    # LG, monk lawful, ...) and, for clerics and paladins, one step from the
    # deity are fixed; within them race tendency, deity and noise decide.
    alignment_of = {
        index: choose_alignment(
            seed, index,
            allowed_of[index] if index in allowed_of else classes[class_of[index]].allowed_alignments,
            races[traits[index][0]].alignment_tendency or None,
            deity_alignment.get(deity_of[index]),
            allowed_and_bound(class_key[index])[1],
        )
        for index in range(len(traits))
    }
    # Step 9c: personality (engine/personality.py), drawn from the alignment.
    personality_entries = {t.code: t for t in PersonalityType.objects.filter(is_active=True).order_by("code")}
    personality_types = [(t.code, t.weight, t.alignment_weights) for t in personality_entries.values()]
    personality_of = {
        index: choose_personality(make_rng(seed, "personality", index), personality_types, alignment_of[index])
        for index in range(len(traits))
    }

    report(0.5, _("Jobs and businesses"))
    # Step 10: jobs (engine/employment.py). The settlement's businesses and
    # holy sites (the same counts as on the settlement page) are staffed with
    # people of a fitting class, owners first; holy sites only with followers
    # of their deity. Commoners without a business job farm or labour,
    # warriors serve under arms; everyone else without a fitting job has no
    # profession.
    businesses, jobs, owners, profession_of, fortunes = plan_jobs(
        settlement, class_of, level_of, deity_of, faiths["counts"],
        {index: person[0] for index, person in enumerate(traits)})
    professions = {
        p.slug: p for p in Profession.objects.filter(slug__in=set(profession_of.values()))
    }

    report(0.58, _("Guilds, wealth and roles"))
    # Step 10b: guilds (engine/guilds.py). A trade with enough businesses
    # has a guild; its master is one of their owners and holds the guild's
    # skill as a second profession skill.
    guild_entries, guild_masters = plan_guilds(settlement, businesses, owners, fortunes, level_of, traits)
    guild_skill = {index: guild_entries[slug].skill for slug, index in guild_masters.items()
                   if index is not None}

    # Step 13: wealth (engine/wealth.py): the DMG NPC gear value of the
    # level, times the class's share, more for business owners, with
    # personal variation. Its own random stream per person. Stored for
    # everyone: roles use it.
    owner_indexes = set(owners.values())
    wealth_of = {
        index: roll_wealth(make_rng(seed, "wealth", index), level_of[index],
                           classes[class_of[index]].wealth_factor, index in owner_indexes)
        for index in range(len(traits))
    }

    deities = {deity.slug: deity for deity in Deity.objects.filter(
        slug__in={d for d in deity_of.values() if d} | {deity for _t, deity in businesses.values() if deity})}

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


    # Notable people: business owners, office holders (guildmasters too) and
    # everyone at the two highest levels of their class. Only they get their
    # details now (steps 11 to 14, world/details.py: skills, feats, spells,
    # familiar, equipment, personal items, languages); everyone else gets
    # them the first time their character sheet is opened.
    notable = set(owner_indexes)
    notable.update(holder for _slug, _seat, holder, _vacancy, _pred in office_seats
                   if holder is not None and holder < len(traits))
    notable.update(master for master in guild_masters.values() if master is not None)
    notable.update(plan_of)  # everyone with a prestige class
    for members in members_of.values():
        top = sorted({level_of[index] for index in members}, reverse=True)[:2]
        notable.update(index for index in members if level_of[index] in top)

    # Their relationships are made now too (engine/relationships.py), also
    # in the tests, which make everyone's details at once.
    related = set(notable)
    if getattr(django_settings, "GENERATE_ALL_DETAILS", False):
        notable = set(range(len(traits)))  # tests: everyone in full at once

    detail_context = DetailContext(settlement, counts, dominant_slugs, classes)
    record_race = {record[0]: record[2] for record in families.records}
    details = {}
    report(0.65, _("Character sheets of the notable people"))
    for done, index in enumerate(sorted(notable)):
        if done % 100 == 0:
            report(0.65 + 0.2 * done / max(1, len(notable)),
                   _("Character sheets of the notable people (%(done)s of %(total)s)")
                   % {"done": done, "total": len(notable)})
        status, spouse = marital[index]
        late = families.late_spouse.get(index)
        base = {
            "index": index, "race": traits[index][0], "sex": traits[index][1],
            "age_group": traits[index][2], "class": class_of[index], "level": level_of[index],
            "path": path_of[index], "scores": ability_scores[index], "profession": profession_of.get(index),
            "guild_skill": guild_skill.get(index), "deity": deity_of[index],
            "alignment": alignment_of[index], "wealth": wealth_of[index],
            "owner": index in owner_indexes, "marital": status,
            "partner_name": traits[spouse][4] if spouse is not None and status in (
                MaritalStatus.MARRIED, MaritalStatus.COURTING) else None,
            "spouse_race": traits[spouse][0] if spouse is not None
            else record_race.get(late) if late is not None else None,
            "plan": plan_of.get(index),
        }
        details[index] = person_details(detail_context, base)
        if index in plan_of and planner.missing(path_of[index], traits[index][0], alignment_of[index],
                                                ability_scores[index], details[index]):
            # The planned prestige class did not work out (an ability, a
            # feat or a spell fell short): the levels go to the base classes.
            path_of[index] = planner.without_prestige(path_of[index])
            plan_of.pop(index)
            hit_points[index] = hit_points_of(index)
            details[index] = person_details(detail_context, {**base, "path": path_of[index], "plan": None})
    catalog = detail_context.catalog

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
            class_levels=path_of[index],
            hit_points=hit_points[index] + (details[index]["extra_hp"] if index in details else 0),
            wealth_gp=wealth_of[index],
            marital_status=marital[index][0],
            deity=deities.get(deity_of[index]), alignment=alignment_of[index],
            personality=personality_entries.get(personality_of[index]),
            detailed=index in details,
            # Class features, spells per day and caster level follow from
            # class, level and scores: not stored (world/sheet.py recompute).
            class_features=[],
            **({field: details[index][field] for field in DETAIL_FIELDS
                if field != "spellcasting"} if index in details else {}),
            spellcasting=stored_spellcasting(details[index]["spellcasting"]) if index in details else {},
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

    report(0.87, _("Saving"))
    fingerprint = settlement_fingerprint(settlement)
    # atomic: if anything fails halfway, the old people are still there.
    with transaction.atomic():
        # The owner's bookmarks and notes stay (world/marks.py).
        refresh_marks(settlement, [MarkKind.PERSON, MarkKind.BUSINESS])
        settlement.offices.all().delete()
        settlement.organizations.all().delete()
        settlement.businesses.all().delete()
        Person.records.filter(settlement=settlement).delete()
        # The districts and their streets first (world/districts.py), so each
        # business can be placed in one; made again with every generation.
        district_rows, street_rows = store_districts(settlement, Counter(slug for slug, _n in businesses))
        places = place_rows(seed, businesses, district_rows, street_rows)
        # Step 17: households and where they live (engine/households.py).
        homes = plan_homes(settlement, traits, marital, families, ability_scores, wealth_of, owners, jobs,
                           places, district_rows)
        for index, (household, district) in homes.items():
            fields[index].update(household=household, district=district)
        stored = {}
        new_businesses = []
        names = plan_business_names(settlement, businesses, owners, fields, families)
        wealth_at = {key: district.wealth if district else parameters["wealth"]
                     for key, (district, _street) in ((key, places.get(key, (None, None))) for key in businesses)}
        for key, (business_type, deity) in businesses.items():
            district, street = places.get(key, (None, None))
            business = Business(settlement=settlement, business_type=business_type,
                                number=key[1], deity=deities.get(deity), name=names.get(key, ""),
                                fortune=fortunes.get(key, 0), district=district, street=street,
                                standing=business_standing(make_rng(seed, "standing", *key), wealth_at[key],
                                                           fortunes.get(key, 0)))
            stored[key] = business
            new_businesses.append(business)
        Business.objects.bulk_create(new_businesses, batch_size=1000)
        # Step 16: what each business has for sale (engine/stock.py).
        casters = race_casters(businesses, classes, traits, path_of, ability_scores)
        stock = plan_stock(settlement, parameters, businesses, fortunes, catalog, wealth_at, casters)
        item_ids = dict(Item.objects.filter(slug__in={r["item"] for rows in stock.values()
                                                      for r in rows if r["item"]}).values_list("slug", "id"))
        StockEntry.objects.bulk_create([
            StockEntry(business=stored[key], position=position, item_id=item_ids.get(row["item"]),
                       **{field: row[field] for field in STOCK_FIELDS})
            for key, rows in stock.items() for position, row in enumerate(rows)
        ], batch_size=2000)

        # With people, a district's adults are those who live there.
        lived = Counter(district.number for index, (_h, district) in homes.items()
                        if district is not None and index < len(traits))
        for number, district in district_rows.items():
            district.adults = lived.get(number, 0)
        District.objects.bulk_update(district_rows.values(), ["adults"], batch_size=1000)

        # In batches (SAVE_BATCH people): each batch's objects and fields
        # are dropped once stored, and only the ids are kept, so a large
        # city does not hold every person in memory at once.
        saved = {}                       # index -> id
        total, done = len(fields), 0
        for level in sorted(generations):
            members = sorted(generations[level])
            for start in range(0, len(members), SAVE_BATCH):
                batch = []
                for index in members[start:start + SAVE_BATCH]:
                    batch.append(Person(
                        settlement=settlement,
                        mother_id=saved.get(families.mother.get(index)),
                        father_id=saved.get(families.father.get(index)),
                        workplace=stored[jobs[index][0]] if index in jobs else None,
                        **fields.pop(index),
                    ))
                Person.records.bulk_create(batch)
                saved.update((person.index, person.pk) for person in batch)
                done += len(batch)
                report(0.87 + 0.1 * done / max(1, total),
                       _("Saving (%(done)s of %(total)s)") % {"done": done, "total": total})
                del batch

        # Partner links go both ways, so they need both ids: a second pass.
        # A widowed person's partner is their late spouse.
        partner_of = {index: marital[index][1] for index in range(len(traits))
                      if marital[index][1] is not None}
        for index, spouse in families.late_spouse.items():
            partner_of[index], partner_of[spouse] = spouse, index
        for wife, husband in families.couples:
            partner_of[wife], partner_of[husband] = husband, wife
        _set_links(Person, "partner", [(saved[i], saved[o]) for i, o in partner_of.items()])

        for key, owner_index in owners.items():
            stored[key].owner_id = saved[owner_index]
        _set_links(Business, "owner", [(stored[key].pk, saved[o]) for key, o in owners.items()])

        Office.objects.bulk_create([
            Office(settlement=settlement, role=role_entries[slug], seat=seat,
                   holder_id=saved.get(holder), vacancy=vacancy, predecessor_id=saved.get(predecessor))
            for slug, seat, holder, vacancy, predecessor in office_seats
        ] + [
            # One Guildmaster seat per guild.
            Office(settlement=settlement, role=role_entries[GUILDMASTER], seat=seat,
                   holder_id=saved.get(master), guild=guild_entries[slug],
                   vacancy="" if master is not None else Vacancy.UNFILLED)
            for seat, (slug, master) in enumerate(guild_masters.items(), 1)
            if GUILDMASTER in role_entries
        ], batch_size=1000)

        # Organized groups (engine/organizations.py): companies, the watch,
        # criminal organizations (opt-in) and adventuring parties, of the
        # people who live here.
        holders = {holder for _slug, _seat, holder, _vacancy, _pred in office_seats if holder is not None}
        holders.update(master for master in guild_masters.values() if master is not None)
        staff_of = {}
        for index, job in jobs.items():
            staff_of.setdefault(job[0], []).append(index)
        store_organizations(
            settlement,
            {index: {"class": class_of[index], "level": level_of[index], "alignment": alignment_of[index],
                     "age_group": traits[index][2], "work": jobs[index][0] if index in jobs else None,
                     "busy": index in owner_indexes or index in holders, "family": family_names[index]}
             for index in range(len(traits))},
            {key: {"type": key[0], "staff": staff_of.get(key, [])} for key in businesses}, saved, stored)

        # Relationships of the people with details (engine/relationships.py);
        # everyone else's come with their details.
        make_relationships(list(Person.records.filter(settlement=settlement, index__in=related).order_by("index")),
                           society(settlement))
        settle_marks(settlement, [MarkKind.PERSON, MarkKind.BUSINESS])
        reset_hooks(settlement)
        reset_outbreaks(settlement)

        # update() instead of save(), so "last changed" does not move.
        Settlement.objects.filter(pk=settlement.pk).update(people_fingerprint=fingerprint)
    settlement.people_fingerprint = fingerprint
    report(1, _("Done"))
    return len(traits)


def plan_homes(settlement, traits, marital, families, ability_scores, wealth_of, owners, jobs, places,
               district_rows):
    """Households and their districts (engine/households.py): {person index:
    (household number, District or None)} for every inhabitant and every
    child living here. Married couples share a household with their
    children; a widowed parent may live with a married child. Below small
    town (no districts) everyone still has a household."""
    seed = settlement.seed
    residents = range(len(traits))
    spouse = {index: marital[index][1] for index in residents
              if marital[index][0] == MaritalStatus.MARRIED and marital[index][1] is not None
              and marital[index][1] < len(traits)}
    parents = {index: [p for p in (families.mother.get(index), families.father.get(index))
                       if p is not None and p < len(traits)] for index in residents}
    children_here = {}
    for index, presence, *_rest in families.records:
        if presence == Presence.CHILD:
            for parent in (families.mother.get(index), families.father.get(index)):
                if parent is not None and parent < len(traits):
                    children_here.setdefault(parent, []).append(index)
    widowed = [index for index in residents if marital[index][0] == MaritalStatus.WIDOWED]
    households = form_households(residents, spouse, parents, children_here, widowed,
                                 make_rng(seed, "households", "widows"))

    owned = {}
    for key, index in owners.items():
        if key in places:
            owned.setdefault(index, places[key][0].number)
    info = []
    for members in households:
        adults = [m for m in members if m < len(traits)]
        # A mixed couple counts as the race of the spouse with more say.
        head = max(adults, key=lambda m: (ability_scores[m]["cha"], -m))
        work = next((places[jobs[m][0]][0].number for m in adults if m in jobs and jobs[m][0] in places), None)
        info.append({"wealth": sum(wealth_of[m] for m in adults), "race": traits[head][0], "adults": len(adults),
                     "owner_of": next((owned[m] for m in adults if m in owned), None), "works_in": work})
    districts = [{"number": d.number, "wealth": d.wealth, "adults": d.adults, "neighbours": d.neighbours,
                  "race": d.race.slug if d.race_id else None} for d in district_rows.values()]
    numbers = place_households(seed, households, districts, info,
                               settlement.effective_parameters["segregation"])
    homes = {}
    for number, (members, district) in enumerate(zip(households, numbers), 1):
        for member in members:
            homes[member] = (number, district_rows.get(district) if district is not None else None)
    return homes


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
    peoples = race_stages(settlement)
    for key in sorted(businesses):
        business_type = businesses[key][0]
        naming = stage_naming(business_type.naming, peoples[key[0]][1]) if key[0] in peoples else business_type.naming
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
        name = business_name(make_rng(settlement.seed, "business name", *key), naming, size,
                             tags, owner, surnames, taken)
        if name:
            taken.add(name.lower())
            names[key] = name
    return names


STOCK_FIELDS = ("name", "description", "tier", "kind", "unit", "price_cp", "quantity", "skill", "dc", "masterwork",
                "origin")


def plan_stock(settlement, parameters, businesses, fortunes, catalog, wealth_at=None, casters=None):
    """The stock of every business (engine/stock.py): {key: rows}. Each
    business has its own random generator, so one business's stock does not
    move when another changes. wealth_at: {key: the wealth of its district}
    (what it carries and its prices follow it); else the settlement's.
    casters: {race pk: its spellcasters here} (race_casters)."""
    size = community_size(settlement.population)
    prices = stock_price_rules(settlement, parameters, businesses)
    local = set(settlement_resources(settlement, resource_catalog()))
    stock = {}
    peoples = race_stages(settlement)
    hired = {slug for business_type, _deity in businesses.values() for entry in business_type.stock or ()
             for slug in entry.get("spells") or ()}
    spells = {spell.slug: {"name": spell.name, "levels": spell.class_levels}
              for spell in Spell.objects.filter(slug__in=hired, is_active=True)}
    for key, (business_type, _deity) in businesses.items():
        stock[key] = stock_for(make_rng(settlement.seed, "stock", *key), business_type.stock or [], catalog, size,
                               (wealth_at or {}).get(key, parameters["wealth"]), parameters["magic"], fortunes.get(key, 0),
                               prices, local, peoples.get(key[0], (0, None))[0],
                               (casters or {}).get(business_type.race_id, ()), spells)
    return stock


def race_casters(businesses, classes, traits, path_of, ability_scores):
    """{race pk: [{"name", "list", "level", "top"}]}: who of a race can cast
    the spells its building sells (engine/stock.py). Only for races with such
    a building here. Those with a fixed set of known spells (sorcerers,
    bards) are left out: whether they know a spell is not settled yet."""
    races = {business_type.race.slug: business_type.race_id for business_type, _deity in businesses.values()
             if business_type.race_id and any("spells" in entry for entry in business_type.stock or ())}
    casters = {}
    for index, person in enumerate(traits if races else ()):
        if person[0] not in races:
            continue
        for slug, level in class_totals(path_of[index]).items():
            character_class = classes.get(slug)
            casting = character_class.spellcasting if character_class else None
            if not casting or casting.get("style") == "spontaneous" or level > len(character_class.progression):
                continue
            casters.setdefault(races[person[0]], []).append({
                "name": character_class.name, "list": casting["list"], "level": caster_level(level, casting),
                "top": highest_castable(character_class.progression[level - 1],
                                        ability_scores[index][casting["ability"]])})
    return casters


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
                         settlement.tag_set, business_counts)
    # Guildmasters are chosen with the guilds (plan_guilds), one seat per
    # guild; they count as holding a role already.
    counts.pop(GUILDMASTER, None)
    taken = [index for index in (guild_masters or {}).values() if index is not None]
    seats = assign_holders(make_rng(seed, "role holders"), roles, counts, candidates, size, recent_deaths,
                           taken)
    return seats, entries


def plan_jobs(settlement, class_of, level_of, deity_of=None, followers=None, race_of=None):
    """Which businesses and holy sites the settlement has and who works where.

    class_of, level_of: dicts of person index -> class slug / level.
    deity_of:  dict of person index -> deity slug or None (default: nobody).
    followers: dict of deity slug -> followers, for the holy sites (default:
               the settlement's faiths, world/previews.py).
    race_of:   dict of person index -> race slug: a race's building is
               staffed first, with its own people.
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
        ).select_related("owner_profession", "race").prefetch_related("professions")
    }

    # Religiosity moves the staff of holy sites towards clerics: twice the
    # cleric weight at 100, half at 0 (and the other way round for commoners).
    shift = 2 ** ((settlement.effective_parameters["religiosity"] - 50) / 50)

    businesses = {}
    staffing = []
    peoples = race_stages(settlement)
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
            low, high = peoples.get(business_type.slug, (0, {}))[1].get("staff") or business_type.staff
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
    jobs, owners = {}, {}
    if race_of:
        for entry in [entry for entry in staffing if entry[0][0] in peoples]:
            race = types[entry[0][0]].race.slug
            hired, owned = staff_businesses(
                seed, [entry], [p for p in people if race_of[p[0]] == race and p[0] not in jobs], weights, guards)
            jobs.update(hired)
            owners.update(owned)
            staffing.remove(entry)
        people = [p for p in people if p[0] not in jobs]
    hired, owned = staff_businesses(seed, staffing, people, weights, guards)
    jobs.update(hired)
    owners.update(owned)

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

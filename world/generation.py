"""Generating and storing the people of a settlement."""
import hashlib
import json

from django.db import transaction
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
from engine.marriage import assign_marriages, life_position, mixed_marriage_weight
from engine.names import person_name
from engine.people import age_group_counts, age_group_order, person_traits, race_order
from rules.models import CharacterClass, Race

from .models import Person, Settlement
from .previews import class_counts, highest_levels, race_counts

# Settlements with more inhabitants cannot be generated yet. Larger ones need
# lazy generation, which comes later.
GENERATION_LIMIT = 10_000

# Raise this number whenever a change to the engine makes the people of
# existing settlements different. Their stored fingerprints then no longer
# match, and the page marks them as outdated.
GENERATION_VERSION = 10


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
    races = {race.slug: race for race in Race.objects.filter(slug__in=counts)}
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

    people = [
        Person(
            settlement=settlement, index=index, race=races[slug],
            sex=sex, age_group=group, age=age,
            given_name=given, family_name=family,
            character_class=classes[class_of[index]], level=level_of[index],
            hit_points=hit_points[index],
            marital_status=marital[index][0],
            **{f"{ability}_score": ability_scores[index][ability] for ability in ABILITIES},
        )
        for index, (slug, sex, group, age, given, family) in enumerate(traits)
    ]

    fingerprint = settlement_fingerprint(settlement)
    # atomic: if anything fails halfway, the old people are still there.
    with transaction.atomic():
        settlement.people.all().delete()
        Person.objects.bulk_create(people, batch_size=1000)

        # The partner links need the database ids, which exist only now. So
        # the couples are linked in a second pass (both directions).
        pairs = [
            (index, partner_index)
            for index, (status, partner_index) in marital.items()
            if partner_index is not None
        ]
        if pairs:
            by_index = {person.index: person for person in settlement.people.only("index")}
            linked = []
            for index, partner_index in pairs:
                person = by_index[index]
                person.partner = by_index[partner_index]
                linked.append(person)
            Person.objects.bulk_update(linked, ["partner"], batch_size=1000)

        # update() instead of save(), so "last changed" does not move.
        Settlement.objects.filter(pk=settlement.pk).update(people_fingerprint=fingerprint)
    settlement.people_fingerprint = fingerprint
    return len(people)
"""Generating and storing the people of a settlement."""
import hashlib
import json

from django.db import transaction
from django.utils.translation import gettext as _

from engine.people import person_traits, race_order
from rules.models import Race

from .models import Person, Settlement
from .previews import race_counts

# Settlements with more inhabitants cannot be generated yet. Larger ones need
# lazy generation, which comes later.
GENERATION_LIMIT = 10_000


class GenerationError(Exception):
    """People cannot be generated; the message is shown to the user."""


def settlement_fingerprint(settlement):
    """A hash of every input that changes the people (not of the name).

    Race data (such as age brackets) and engine changes are not included:
    after editing those, generate the people again by hand.
    """
    data = {
        "seed": settlement.seed,
        "population": settlement.population,
        "parameters": settlement.effective_parameters,
        "tags": sorted(settlement.tags),
        "dominant": sorted(settlement.dominant_races.values_list("slug", flat=True)),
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

    races = {race.slug: race for race in Race.objects.filter(slug__in=counts)}
    ages = {
        slug: (race.adulthood_age, race.middle_age, race.old_age, race.venerable_age)
        for slug, race in races.items()
    }

    people = []
    for index, slug in enumerate(race_order(settlement.seed, counts)):
        sex, age_group, age = person_traits(settlement.seed, index, ages[slug])
        people.append(Person(
            settlement=settlement, index=index, race=races[slug],
            sex=sex, age_group=age_group, age=age,
        ))

    fingerprint = settlement_fingerprint(settlement)
    # atomic: if anything fails halfway, the old people are still there.
    with transaction.atomic():
        settlement.people.all().delete()
        Person.objects.bulk_create(people, batch_size=1000)
        # update() instead of save(), so "last changed" does not move.
        Settlement.objects.filter(pk=settlement.pk).update(people_fingerprint=fingerprint)
    settlement.people_fingerprint = fingerprint
    return len(people)
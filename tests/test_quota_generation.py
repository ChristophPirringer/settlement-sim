from collections import Counter

import pytest

from engine.classes import level_counts
from engine.people import age_group_counts
from rules.models import CharacterClass, Race
from world.generation import generate_people
from world.models import Settlement
from world.previews import class_counts, highest_levels, race_counts

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1")


def make_town(owner, name, population, seed):
    town = Settlement.objects.create(
        owner=owner, name=name, population=population, seed=seed)
    town.dominant_races.add(Race.objects.get(slug="human"))
    return town


def count(town, field):
    return Counter(town.people.values_list(field, flat=True))


def test_generated_classes_match_the_quotas_exactly(owner, srd_loaded):
    town = make_town(owner, "Oakford", 400, 11)

    generate_people(town)

    expected = {slug: n for slug, n in class_counts(town).items() if n}
    assert count(town, "character_class__slug") == Counter(expected)


def test_generated_races_match_the_race_preview_exactly(owner, srd_loaded):
    town = make_town(owner, "Oakford", 400, 11)

    generate_people(town)

    expected = {slug: n for slug, n in race_counts(town)[0].items() if n}
    assert count(town, "race__slug") == Counter(expected)


def test_age_groups_are_exact(owner, srd_loaded):
    town = make_town(owner, "Oakford", 400, 11)

    generate_people(town)

    expected = {group: n for group, n in age_group_counts(town.seed, 400).items() if n}
    assert count(town, "age_group") == Counter(expected)


def test_level_counts_within_each_class_are_exact(owner, srd_loaded):
    town = make_town(owner, "Oakford", 2000, 11)
    generate_people(town)
    tops = highest_levels(town)

    for slug in set(town.people.values_list("character_class__slug", flat=True)):
        members = town.people.filter(character_class__slug=slug)
        ratio = CharacterClass.objects.get(slug=slug).level_ratio
        expected = level_counts(town.seed, slug, ratio, tops[slug], members.count())

        generated = Counter(members.values_list("level", flat=True))
        assert generated == Counter({level: n for level, n in expected.items() if n})


def test_older_people_have_higher_levels_on_average(owner, srd_loaded):
    town = make_town(owner, "Greenhaven", 3000, 5)
    generate_people(town)

    def mean_level(groups):
        levels = list(
            town.people.filter(age_group__in=groups).values_list("level", flat=True))
        return sum(levels) / len(levels)

    assert mean_level(["old", "venerable"]) > mean_level(["adult"])


def test_the_same_parameters_with_different_seeds_give_different_settlements(owner, srd_loaded):
    first = make_town(owner, "First", 1000, 1)
    second = make_town(owner, "Second", 1000, 2)
    generate_people(first)
    generate_people(second)

    assert count(first, "race__slug") != count(second, "race__slug")
    assert count(first, "character_class__slug") != count(second, "character_class__slug")
    assert count(first, "age_group") != count(second, "age_group")
from collections import Counter

import pytest

from engine.classes import level_counts
from engine.people import age_group_counts
from rules.models import CharacterClass
from world.previews import class_counts, highest_levels, race_counts

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    """Built once for this file (conftest.make_town)."""
    return make_town("Oakford", 400, 11)


@pytest.fixture(scope="module")
def big_town(make_town):
    return make_town("Greenhaven", 2000, 11)


def count(town, field):
    return Counter(town.people.values_list(field, flat=True))


def test_generated_classes_match_the_quotas_exactly(town):
    expected = {slug: n for slug, n in class_counts(town).items() if n}
    assert count(town, "character_class__slug") == Counter(expected)


def test_generated_races_match_the_race_preview_exactly(town):
    expected = {slug: n for slug, n in race_counts(town)[0].items() if n}
    assert count(town, "race__slug") == Counter(expected)


def test_age_groups_are_exact(town):
    expected = {group: n for group, n in age_group_counts(town.seed, 400).items() if n}
    assert count(town, "age_group") == Counter(expected)


def test_level_counts_within_each_class_are_exact(big_town):
    town = big_town
    tops = highest_levels(town)

    for slug in set(town.people.values_list("character_class__slug", flat=True)):
        members = town.people.filter(character_class__slug=slug)
        ratio = CharacterClass.objects.get(slug=slug).level_ratio
        expected = level_counts(town.seed, slug, ratio, tops[slug], members.count())

        generated = Counter(members.values_list("level", flat=True))
        assert generated == Counter({level: n for level, n in expected.items() if n})


def test_older_people_have_higher_levels_on_average(big_town):
    town = big_town

    def mean_level(groups):
        levels = list(
            town.people.filter(age_group__in=groups).values_list("level", flat=True))
        return sum(levels) / len(levels)

    assert mean_level(["old", "venerable"]) > mean_level(["adult"])


def test_the_same_parameters_with_different_seeds_give_different_settlements(town, make_town):
    first = town
    second = make_town("Second", 400, 2)

    assert count(first, "race__slug") != count(second, "race__slug")
    assert count(first, "character_class__slug") != count(second, "character_class__slug")
    assert count(first, "age_group") != count(second, "age_group")
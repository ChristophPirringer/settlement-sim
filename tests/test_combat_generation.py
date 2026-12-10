import pytest

from engine.abilities import modifier
from rules.models import Race
from world.generation import generate_people
from world.models import Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def town(django_user_model, srd_loaded):
    owner = django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1")
    settlement = Settlement.objects.create(
        owner=owner, name="Greenhaven", population=3000, seed=7)
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    generate_people(settlement)
    return settlement


def test_hit_points_are_within_the_possible_range(town):
    for person in town.people.select_related("character_class"):
        per_level_max = max(1, person.character_class.hit_die + modifier(person.con_score))

        assert person.level <= person.hit_points <= person.level * per_level_max


def test_first_level_people_have_exactly_the_maximum(town):
    first_level = town.people.filter(level=1).select_related("character_class")

    assert first_level.count() > 100
    for person in first_level:
        expected = max(1, person.character_class.hit_die + modifier(person.con_score))
        assert person.hit_points == expected


def test_hit_points_are_repeatable(town):
    first = list(town.people.values_list("hit_points", flat=True))

    generate_people(town)

    assert list(town.people.values_list("hit_points", flat=True)) == first


def test_higher_levels_have_more_hit_points(town):
    def mean(people):
        values = list(people.values_list("hit_points", flat=True))
        return sum(values) / len(values)

    assert mean(town.people.filter(level__gte=2)) > mean(town.people.filter(level=1)) + 1.5
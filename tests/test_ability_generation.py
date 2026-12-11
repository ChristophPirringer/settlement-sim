import pytest

from accounts.models import UserSettings
from engine.abilities import ABILITIES
from rules.models import ClassType
from world.generation import generate_people, people_status

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    """Built once for this file (conftest.make_town)."""
    return make_town("Greenhaven", 2000, 5)


@pytest.fixture(scope="module")
def small_town(make_town):
    """Generated again in some tests: small, so that is quick."""
    return make_town("Oakford", 100, 5)


def scores(person):
    return [getattr(person, f"{ability}_score") for ability in ABILITIES]


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def test_every_person_has_scores_in_a_sane_range(town):
    for person in town.people.all():
        assert all(1 <= score <= 25 for score in scores(person))


def test_the_method_changes_the_scores(small_town):
    town = small_town
    first = [scores(p) for p in town.people.all()]

    UserSettings.objects.update_or_create(user=town.owner, defaults={"ability_method": "3d6"})
    generate_people(town)

    assert [scores(p) for p in town.people.all()] != first


def test_the_default_method_uses_the_dmg_array(town):
    # A young human NPC below level 4 has no racial, age or level change.
    plain = town.people.filter(
        race__slug="human", age_group="adult",
        character_class__class_type="npc", level__lt=4,
    )

    assert plain.count() > 20
    for person in plain:
        assert sorted(scores(person), reverse=True) == [13, 12, 11, 10, 9, 8]


def test_older_people_are_weaker_but_wiser(town):
    adults = list(town.people.filter(age_group="adult"))
    aged = list(town.people.filter(age_group__in=["old", "venerable"]))

    def physical(people):
        return mean(p.str_score + p.dex_score + p.con_score for p in people) / 3

    def mental(people):
        return mean(p.int_score + p.wis_score + p.cha_score for p in people) / 3

    assert physical(adults) > physical(aged) + 1.5
    assert mental(aged) > mental(adults) + 1.0


def test_changing_the_method_makes_people_outdated(small_town):
    town = small_town
    assert people_status(town, town.people.count()) == "current"

    UserSettings.objects.update_or_create(user=town.owner, defaults={"ability_method": "4d6"})

    assert people_status(town, town.people.count()) == "outdated"


def test_racial_modifiers_show_in_the_scores(town, make_town):
    dwarves = make_town("Deep", 800, 3, races=("dwarf",), parameters={"homogeneity": 100})
    humans = town

    def adult_con(town, race):
        return mean(
            p.con_score for p in town.people.filter(age_group="adult", race__slug=race))

    assert adult_con(dwarves, "dwarf") > adult_con(humans, "human") + 1.0  # about +2


def test_the_class_types_match_the_engine():
    assert ClassType.NPC.value == "npc"
    assert ClassType.PC.value == "pc"
    assert ClassType.PRESTIGE.value == "prestige"
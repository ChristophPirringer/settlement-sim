import pytest

from accounts.models import UserSettings
from engine.abilities import ABILITIES
from rules.models import ClassType, Race
from world.generation import generate_people, people_status
from world.models import Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1")


def make_town(owner, name, population, seed, races=("human",), parameters=None):
    town = Settlement.objects.create(
        owner=owner, name=name, population=population, seed=seed,
        parameters=parameters or {})
    town.dominant_races.set(Race.objects.filter(slug__in=races))
    return town


def scores(person):
    return [getattr(person, f"{ability}_score") for ability in ABILITIES]


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def test_every_person_has_scores_in_a_sane_range(owner, srd_loaded):
    town = make_town(owner, "Oakford", 300, 5)

    generate_people(town)

    for person in town.people.all():
        assert all(1 <= score <= 25 for score in scores(person))


def test_scores_are_repeatable(owner, srd_loaded):
    town = make_town(owner, "Oakford", 200, 5)
    generate_people(town)
    first = [(p.index, scores(p)) for p in town.people.all()]

    generate_people(town)

    assert [(p.index, scores(p)) for p in town.people.all()] == first


def test_the_method_changes_the_scores(owner, srd_loaded):
    town = make_town(owner, "Oakford", 200, 5)
    generate_people(town)
    first = [scores(p) for p in town.people.all()]

    UserSettings.objects.update_or_create(user=owner, defaults={"ability_method": "3d6"})
    generate_people(town)

    assert [scores(p) for p in town.people.all()] != first


def test_the_default_method_uses_the_dmg_array(owner, srd_loaded):
    town = make_town(owner, "Oakford", 300, 5)
    generate_people(town)

    # A young human NPC below level 4 has no racial, age or level change.
    plain = town.people.filter(
        race__slug="human", age_group="adult",
        character_class__class_type="npc", level__lt=4,
    )

    assert plain.count() > 20
    for person in plain:
        assert sorted(scores(person), reverse=True) == [13, 12, 11, 10, 9, 8]


def test_older_people_are_weaker_but_wiser(owner, srd_loaded):
    town = make_town(owner, "Greenhaven", 2000, 5)
    generate_people(town)
    adults = list(town.people.filter(age_group="adult"))
    aged = list(town.people.filter(age_group__in=["old", "venerable"]))

    def physical(people):
        return mean(p.str_score + p.dex_score + p.con_score for p in people) / 3

    def mental(people):
        return mean(p.int_score + p.wis_score + p.cha_score for p in people) / 3

    assert physical(adults) > physical(aged) + 1.5
    assert mental(aged) > mental(adults) + 1.0


def test_changing_the_method_makes_people_outdated(owner, srd_loaded):
    town = make_town(owner, "Oakford", 100, 5)
    generate_people(town)
    assert people_status(town, town.people.count()) == "current"

    UserSettings.objects.update_or_create(user=owner, defaults={"ability_method": "4d6"})

    assert people_status(town, town.people.count()) == "outdated"


def test_racial_modifiers_show_in_the_scores(owner, srd_loaded):
    dwarves = make_town(owner, "Deep", 1500, 3, races=("dwarf",), parameters={"homogeneity": 100})
    humans = make_town(owner, "Field", 1500, 3, parameters={"homogeneity": 100})
    generate_people(dwarves)
    generate_people(humans)

    def adult_con(town, race):
        return mean(
            p.con_score for p in town.people.filter(age_group="adult", race__slug=race))

    assert adult_con(dwarves, "dwarf") > adult_con(humans, "human") + 1.0  # about +2


def test_the_class_types_match_the_engine():
    assert ClassType.NPC.value == "npc"
    assert ClassType.PC.value == "pc"
    assert ClassType.PRESTIGE.value == "prestige"
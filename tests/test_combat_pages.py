import pytest
from django.test import Client
from django.urls import reverse

from engine.abilities import modifier
from engine.effects import total_bonus
from engine.feats import feat_effects
from engine.progression import base_attack_bonus, base_save
from rules.models import Race
from world.generation import generate_people
from world.models import Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1")


@pytest.fixture
def owner_client(owner):
    client = Client()
    client.force_login(owner)
    return client


def make_town(owner, race, seed=3):
    town = Settlement.objects.create(
        owner=owner, name=f"{race} town", population=400, seed=seed,
        parameters={"homogeneity": 100})
    town.dominant_races.add(Race.objects.get(slug=race))
    generate_people(town)
    return town


def sheets(client, town, race, count=25):
    """(person, sheet) from the character pages of the first people of a race."""
    people = town.people.filter(race__slug=race).order_by("index")[:count]
    return [(person, client.get(reverse("world:person_detail", args=[town.pk, person.number])
                                ).context["sheet"]) for person in people]


def ac_parts(ac):
    return 10 + ac["armor"] + ac["shield"] + ac["dex"] + ac["size"] + ac["natural"] + ac["deflection"] + ac["misc"]


def test_human_numbers_follow_class_abilities_and_gear(owner_client, owner, srd_loaded):
    humans = sheets(owner_client, make_town(owner, "human"), "human")

    assert len(humans) == 25
    for person, sheet in humans:
        cls = person.character_class
        ac = sheet["ac"]
        assert ac["total"] == ac_parts(ac)
        assert ac["size"] == 0 and ac["dex"] <= modifier(person.dex_score)
        assert ac["armor"] >= (sheet["armor"]["bonus"] if sheet["armor"] else 0)
        assert ac["touch"] == ac["total"] - ac["armor"] - ac["shield"] - ac["natural"]
        fort = sheet["saves"][0]
        great_fortitude = total_bonus(feat_effects(person.feats), "save.fort")
        assert fort["base"] == base_save(person.level, cls.fort_progression)
        assert fort["total"] == fort["base"] + modifier(person.con_score) + fort["magic"] + great_fortitude
        bab = base_attack_bonus(person.level, cls.bab_progression)
        assert sheet["grapple"]["total"] == bab + modifier(person.str_score)
        assert sheet["attacks"], "everyone has at least an unarmed strike"


def test_halfling_numbers_include_size_and_racial_effects(owner_client, owner, srd_loaded):
    halflings = sheets(owner_client, make_town(owner, "halfling"), "halfling")

    assert len(halflings) == 25
    for person, sheet in halflings:
        cls = person.character_class
        bab = base_attack_bonus(person.level, cls.bab_progression)
        ac = sheet["ac"]
        assert ac["size"] == 1 and ac["total"] == ac_parts(ac)
        fort = sheet["saves"][0]
        great_fortitude = total_bonus(feat_effects(person.feats), "save.fort")
        assert fort["total"] == (base_save(person.level, cls.fort_progression) + modifier(person.con_score)
                                 + 1 + fort["magic"] + great_fortitude)  # lucky
        assert sheet["grapple"]["total"] == bab + modifier(person.str_score) - 4  # small


def test_the_sheet_shows_the_combat_boxes(owner_client, owner, srd_loaded):
    town = make_town(owner, "human")
    person = town.people.first()

    html = owner_client.get(
        reverse("world:person_detail", args=[town.pk, person.number])).content.decode()

    for label in ("Hit points", "Armor class", "Initiative", "Speed", "Grapple", "Attacks", "Fortitude"):
        assert label in html


def test_people_without_a_class_show_no_numbers(owner_client, owner, srd_loaded):
    town = make_town(owner, "human")
    town.people.filter(index=0).update(character_class=None)

    response = owner_client.get(reverse("world:person_detail", args=[town.pk, 1]))

    assert response.status_code == 200
    assert response.context["person"].character_class is None
    assert response.context["sheet"] is None

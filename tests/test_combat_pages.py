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


def first_page(client, town):
    return client.get(reverse("world:person_list", args=[town.pk])).context["rows"]


def test_human_numbers_follow_class_and_abilities(owner_client, owner, srd_loaded):
    rows = first_page(owner_client, make_town(owner, "human"))
    humans = [(person, stats) for person, stats in rows if person.race.slug == "human"]

    assert len(humans) > 20
    for person, stats in humans:
        cls = person.character_class
        assert stats["ac"] == 10 + modifier(person.dex_score)
        great_fortitude = total_bonus(feat_effects(person.feats), "save.fort")
        assert stats["fort"] == (base_save(person.level, cls.fort_progression)
                                 + modifier(person.con_score) + great_fortitude)
        assert stats["melee"] == base_attack_bonus(person.level, cls.bab_progression) + modifier(person.str_score)


def test_halfling_numbers_include_size_and_racial_effects(owner_client, owner, srd_loaded):
    rows = first_page(owner_client, make_town(owner, "halfling"))
    halflings = [(person, stats) for person, stats in rows if person.race.slug == "halfling"]

    assert len(halflings) > 20
    for person, stats in halflings:
        cls = person.character_class
        bab = base_attack_bonus(person.level, cls.bab_progression)
        assert stats["ac"] == 10 + modifier(person.dex_score) + 1        # small
        great_fortitude = total_bonus(feat_effects(person.feats), "save.fort")
        assert stats["fort"] == (base_save(person.level, cls.fort_progression)
                                 + modifier(person.con_score) + 1 + great_fortitude)  # lucky
        assert stats["melee"] == bab + modifier(person.str_score) + 1    # small
        assert stats["ranged"] == bab + modifier(person.dex_score) + 1   # small; the thrown-weapon bonus is conditional


def test_the_list_shows_the_combat_columns(owner_client, owner, srd_loaded):
    town = make_town(owner, "human")

    html = owner_client.get(reverse("world:person_list", args=[town.pk])).content.decode()

    for label in ("HP", "AC", "Init", "Melee", "Ranged", "Fort", "Ref", "Will"):
        assert f">{label}<" in html


def test_people_without_a_class_show_no_numbers(owner_client, owner, srd_loaded):
    town = make_town(owner, "human")
    town.people.filter(index=0).update(character_class=None)

    response = owner_client.get(reverse("world:person_list", args=[town.pk]))

    assert response.status_code == 200
    person, stats = response.context["rows"][0]
    assert person.character_class is None
    assert stats is None
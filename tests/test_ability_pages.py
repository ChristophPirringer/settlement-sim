import pytest
from django.test import Client
from django.urls import reverse

from engine.abilities import ABILITIES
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


@pytest.fixture
def town(owner, srd_loaded):
    settlement = Settlement.objects.create(
        owner=owner, name="Oakford", population=300, seed=5)
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    generate_people(settlement)
    return settlement


def test_the_people_list_shows_the_ability_columns(owner_client, town):
    response = owner_client.get(reverse("world:person_list", args=[town.pk]))
    html = response.content.decode()

    assert response.status_code == 200
    for label in ("Str", "Dex", "Con", "Int", "Wis", "Cha"):
        assert f">{label}<" in html
    first = response.context["page"].object_list[0]
    assert first.str_score >= 1


def test_the_age_averages_match_the_stored_scores(owner_client, town):
    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    rows = {label: values for label, values in context["ability_averages"]}
    adults = list(town.people.filter(age_group="adult"))
    expected = [
        sum(getattr(p, f"{ability}_score") for p in adults) / len(adults)
        for ability in ABILITIES
    ]
    assert rows["Adult"] == pytest.approx(expected, abs=0.06)
    assert all(len(values) == 6 for values in rows.values())
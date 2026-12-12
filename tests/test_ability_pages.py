import pytest
from django.test import Client
from django.urls import reverse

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


def test_the_sheet_shows_the_ability_columns(owner_client, town):
    person = town.people.first()
    response = owner_client.get(reverse("world:person_detail", args=[town.pk, person.number]))
    html = response.content.decode()

    assert response.status_code == 200
    for label in ("STR", "DEX", "CON", "INT", "WIS", "CHA"):  # as on the 3.5 sheet
        assert f">{label}<" in html
    assert person.str_score >= 1

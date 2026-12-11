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
        owner=owner, name="Oakford", population=400, seed=5)
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    generate_people(settlement)
    return settlement


def test_the_list_shows_status_and_spouse_and_couple_statistics(owner_client, town):
    response = owner_client.get(reverse("world:person_list", args=[town.pk]))
    html = response.content.decode()

    assert ">Status<" in html
    assert ">Spouse<" in html
    assert response.context["couple_stats"]["couples"] > 0


def test_the_marital_summary_adds_up_to_the_population(owner_client, town):
    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    assert [label for label, _ in context["marital_summary"]] == ["Single", "Married", "Widowed"]
    assert sum(count for _, count in context["marital_summary"]) == 400


def test_a_spouse_is_shown_by_name(owner_client, town):
    husband = town.people.filter(sex="male", spouse__isnull=False).select_related("spouse").first()
    page = husband.index // 50 + 1  # fifty people per page, ordered by index

    html = owner_client.get(
        reverse("world:person_list", args=[town.pk]) + f"?page={page}"
    ).content.decode()

    assert husband.spouse.full_name in html
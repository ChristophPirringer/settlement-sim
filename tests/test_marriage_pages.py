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


def test_the_list_shows_status_and_partner_and_couple_statistics(owner_client, town):
    response = owner_client.get(reverse("world:person_list", args=[town.pk]))
    html = response.content.decode()
    stats = response.context["couple_stats"]

    assert ">Status<" in html
    assert ">Partner<" in html
    assert stats["couples"] == stats["married"] + stats["courting"] > 0
    assert stats["with_children"] <= stats["married"]
    assert ">Can have children<" in html


def test_the_marital_summary_adds_up_to_the_population(owner_client, town):
    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    assert [label for label, _ in context["marital_summary"]] == ["Single", "Courting", "Married", "Widowed"]
    assert sum(count for _, count in context["marital_summary"]) == 400


def test_a_partner_is_shown_by_name(owner_client, town):
    person = town.people.filter(partner__isnull=False).select_related("partner").first()
    page = person.index // 50 + 1  # fifty people per page, ordered by index

    html = owner_client.get(
        reverse("world:person_list", args=[town.pk]) + f"?page={page}"
    ).content.decode()

    assert person.partner.full_name in html
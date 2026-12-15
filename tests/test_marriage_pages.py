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


def test_the_list_shows_couple_statistics(owner_client, town):
    response = owner_client.get(reverse("world:person_list", args=[town.pk]))
    html = response.content.decode()
    stats = response.context["couple_stats"]

    assert stats["couples"] == stats["married"] + stats["courting"] > 0
    assert stats["with_children"] <= stats["married"]
    assert ">Can have children <" in html


def test_the_marital_summary_adds_up_to_the_population(owner_client, town):
    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    assert [row[1] for row in context["marital_summary"]] == ["Single", "Courting", "Married", "Widowed"]
    assert sum(row[-1] for row in context["marital_summary"]) == 400


def test_a_partner_is_shown_by_name_on_the_sheet(owner_client, town):
    person = town.people.filter(partner__isnull=False).select_related("partner").first()

    html = owner_client.get(
        reverse("world:person_detail", args=[town.pk, person.number])).content.decode()

    assert ">Marital status<" in html
    assert person.partner.full_name in html


def test_the_marital_status_links_to_the_spouse(owner_client, town):
    def page(person):
        return owner_client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    person = town.people.filter(marital_status="married", partner__isnull=False).select_related("partner").first()
    link = reverse("world:person_detail", args=[town.pk, person.partner.number])
    assert f'Married to <a href="{link}">' in page(person)
    assert "Married to" not in page(town.people.filter(marital_status="single").first())

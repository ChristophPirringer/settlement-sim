import pytest
from django.test import Client
from django.urls import reverse

from rules.models import Race
from world.models import Person, Settlement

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
def other_client(django_user_model):
    user = django_user_model.objects.create_user(
        username="intruder", password="a-long-test-password-1")
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def town(owner, srd_loaded):
    settlement = Settlement.objects.create(
        owner=owner, name="Oakford", population=120, seed=5)
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    return settlement


def test_the_new_pages_require_login(client, town):
    for url in (
        reverse("world:person_list", args=[town.pk]),
        reverse("world:people_generate", args=[town.pk]),
    ):
        response = client.get(url)
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]


def test_generating_needs_post(owner_client, town):
    response = owner_client.get(reverse("world:people_generate", args=[town.pk]))

    assert response.status_code == 405
    assert town.people.count() == 0


def test_generating_creates_the_people_and_shows_the_list(owner_client, town):
    response = owner_client.post(reverse("world:people_generate", args=[town.pk]))

    assert response.status_code == 302
    assert response["Location"] == reverse("world:person_list", args=[town.pk])
    assert town.people.count() == 120


def test_other_users_can_neither_generate_nor_view(other_client, town):
    assert other_client.post(reverse("world:people_generate", args=[town.pk])).status_code == 404
    assert other_client.get(reverse("world:person_list", args=[town.pk])).status_code == 404
    assert town.people.count() == 0


def test_the_list_is_paginated_by_fifty(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    url = reverse("world:person_list", args=[town.pk])

    sizes = [len(owner_client.get(f"{url}?page={n}").context["page"].object_list) for n in (1, 2, 3)]

    assert sizes == [50, 50, 20]


def test_bad_page_numbers_do_not_crash(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    url = reverse("world:person_list", args=[town.pk])

    assert owner_client.get(f"{url}?page=abc").status_code == 200
    assert owner_client.get(f"{url}?page=999").status_code == 200
    assert owner_client.get(f"{url}?page=-3").status_code == 200


def test_the_summaries_add_up_to_the_population(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    for key in ("race_summary", "age_summary", "sex_summary"):
        assert sum(count for _, count in context[key]) == 120


def test_the_detail_page_shows_the_people_status(owner_client, town):
    url = reverse("world:settlement_detail", args=[town.pk])
    assert owner_client.get(url).context["people_status"] == "none"
    assert owner_client.get(url).context["can_generate"] is True

    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    context = owner_client.get(url).context
    assert context["people_status"] == "current"
    assert context["people_count"] == 120


def test_a_too_large_settlement_cannot_be_generated(owner_client, town):
    town.population = 10_001
    town.save()

    response = owner_client.post(reverse("world:people_generate", args=[town.pk]))

    assert response.status_code == 302
    assert response["Location"] == reverse("world:settlement_detail", args=[town.pk])
    assert Person.objects.count() == 0


def test_a_settlement_without_a_dominant_race_cannot_be_generated(owner_client, town):
    town.dominant_races.clear()

    response = owner_client.post(reverse("world:people_generate", args=[town.pk]))

    assert response["Location"] == reverse("world:settlement_detail", args=[town.pk])
    assert Person.objects.count() == 0

def test_the_people_list_shows_names(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    first = town.people.first()

    html = owner_client.get(reverse("world:person_list", args=[town.pk])).content.decode()

    assert first.given_name in html
    assert first.family_name in html

def test_the_class_and_level_summaries_add_up(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    assert sum(count for _, count in context["class_summary"]) == 120
    assert sum(count for _, count in context["level_summary"]) == 120


def test_the_people_list_shows_classes_and_levels(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    first = town.people.select_related("character_class").first()

    html = owner_client.get(reverse("world:person_list", args=[town.pk])).content.decode()

    assert first.character_class.name in html
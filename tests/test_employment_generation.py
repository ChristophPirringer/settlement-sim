from collections import Counter

import pytest
from django.test import Client
from django.urls import reverse

from engine.employment import COUNTRY_CLASSES, MILITARY_CLASSES, MILITARY_WORK, class_weights
from rules.models import Race
from world.generation import generate_people
from world.models import Settlement
from world.previews import business_rows, holy_site_rows

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    """Built once for this file (conftest.make_town)."""
    return make_town("Oakford", 1500, 4)


@pytest.fixture
def owner(town):
    return town.owner


def test_the_businesses_match_the_settlement_page(town):
    rows, _ = business_rows(town)

    expected = Counter({row["slug"]: row["count"] for row in rows})
    for row in holy_site_rows(town):
        expected[row["slug"]] += row["count"]

    stored = Counter(town.businesses.values_list("business_type__slug", flat=True))
    assert stored == expected


def test_staff_have_a_fitting_class_and_a_profession_of_their_business(town):
    staff = town.people.filter(workplace__isnull=False).select_related(
        "profession", "character_class", "workplace__business_type")
    assert staff.count() > 100
    for person in staff:
        allowed = class_weights(person.profession.category, person.profession.class_weights)
        assert person.character_class.slug in allowed, (person.profession.name, person.character_class.slug)
        guards = person.workplace.business_type.guards or {}
        if guards and person.profession.slug == guards.get("profession", "guard"):
            continue  # guards of a business that deals in valuables
        assert person.workplace.business_type.professions.filter(pk=person.profession.pk).exists()


def test_owners_work_at_their_own_business_with_the_owner_profession(town):
    for business in town.businesses.select_related("owner", "business_type__owner_profession"):
        if business.owner:
            assert business.owner.workplace_id == business.pk
            assert business.owner.profession_id == business.business_type.owner_profession_id
            guards = business.business_type.guards or {}
            guard_staff = business.staff.filter(profession__slug=guards.get("profession", "guard")).count() \
                if guards else 0
            assert business.staff.count() - guard_staff <= business.business_type.staff[1]


def test_commoners_without_a_business_job_farm_or_labour(town):
    idle = town.people.filter(workplace__isnull=True, character_class__slug__in=COUNTRY_CLASSES)
    assert idle.exists()
    assert not idle.filter(profession__isnull=True).exists()
    assert set(idle.values_list("profession__category", flat=True)) <= {"farming", "labour"}


def test_warriors_without_a_business_job_serve_under_arms(town):
    idle = town.people.filter(workplace__isnull=True, character_class__slug__in=MILITARY_CLASSES)
    assert idle.exists()
    assert set(idle.values_list("profession__slug", flat=True)) <= set(MILITARY_WORK)


def test_the_pages_show_professions_and_businesses(owner, town):
    client = Client()
    client.force_login(owner)

    people_page = client.get(reverse("world:person_list", args=[town.pk]))
    assert ">Profession<" in people_page.content.decode()
    assert people_page.context["work_stats"]["at_business"] > 0

    businesses_page = client.get(reverse("world:business_list", args=[town.pk]))
    assert businesses_page.status_code == 200
    assert "#1" in businesses_page.content.decode()


def test_other_users_cannot_see_the_businesses(town, django_user_model):
    stranger = django_user_model.objects.create_user(
        username="stranger", password="a-long-test-password-1")
    client = Client()
    client.force_login(stranger)

    assert client.get(reverse("world:business_list", args=[town.pk])).status_code == 404

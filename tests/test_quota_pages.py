from collections import Counter

import pytest
from django.test import Client
from django.urls import reverse

from rules.models import Race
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


def make_town(owner, name, population, seed):
    town = Settlement.objects.create(
        owner=owner, name=name, population=population, seed=seed)
    town.dominant_races.add(Race.objects.get(slug="human"))
    return town


def test_the_class_preview_matches_the_generated_people(owner_client, owner, srd_loaded):
    town = make_town(owner, "Oakford", 300, 8)
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    context = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).context

    preview = {row["slug"]: row["count"] for row in context["class_rows"]}
    generated = Counter(town.people.values_list("character_class__slug", flat=True))
    assert preview == dict(generated)


def test_the_faith_split_varies_with_the_seed(owner_client, owner, srd_loaded):
    def faiths(seed):
        town = make_town(owner, f"Town {seed}", 5000, seed)
        context = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).context
        return [(row["slug"], row["count"]) for row in context["deity_rows"]]

    assert faiths(1) != faiths(2)
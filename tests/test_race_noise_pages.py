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


def race_rows(client, owner, seed, races, population, parameters=None):
    town = Settlement.objects.create(
        owner=owner, name=f"Town {seed}", population=population, seed=seed,
        parameters=parameters or {})
    town.dominant_races.set(Race.objects.filter(slug__in=races))
    context = client.get(reverse("world:settlement_detail", args=[town.pk])).context
    return {row["slug"]: row["count"] for row in context["race_rows"]}


def test_same_inputs_with_different_seeds_give_different_dominant_counts(owner_client, owner, srd_loaded):
    counts = {race_rows(owner_client, owner, seed, ["human"], 1000)["human"] for seed in range(10)}

    assert len(counts) > 5


def test_the_dominant_share_stays_near_the_slider(owner_client, owner, srd_loaded):
    shares = [
        race_rows(owner_client, owner, seed, ["human"], 1000)["human"] / 1000
        for seed in range(20)
    ]

    assert 0.72 < sum(shares) / len(shares) < 0.86  # the slider's 79%, varied


def test_several_dominant_races_do_not_split_exactly_in_half(owner_client, owner, srd_loaded):
    unequal = 0
    for seed in range(10):
        rows = race_rows(
            owner_client, owner, seed, ["elf", "dwarf"], 2000, {"homogeneity": 100})
        assert rows["elf"] > 0 and rows["dwarf"] > 0
        unequal += rows["elf"] != rows["dwarf"]

    assert unequal >= 9
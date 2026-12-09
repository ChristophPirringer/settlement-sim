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


def make_town(owner, seed, races, population=200, parameters=None):
    town = Settlement.objects.create(
        owner=owner, name=f"Town {seed}", population=population, seed=seed,
        parameters=parameters or {})
    town.dominant_races.set(Race.objects.filter(slug__in=races))
    return town


def deity_rows(client, town):
    context = client.get(reverse("world:settlement_detail", args=[town.pk])).context
    return context["deity_rows"], context["deity_total"]


def test_a_half_orc_settlement_always_has_gruumsh(owner_client, owner, srd_loaded):
    for seed in range(30):
        rows, _ = deity_rows(owner_client, make_town(owner, seed, ["half-orc"]))

        gruumsh = [row for row in rows if row["slug"] == "gruumsh"]
        assert len(gruumsh) == 1
        assert gruumsh[0]["patron"] is True


def test_a_dwarven_settlement_always_has_moradin(owner_client, owner, srd_loaded):
    for seed in range(30):
        rows, _ = deity_rows(owner_client, make_town(owner, seed, ["dwarf"]))

        assert "moradin" in {row["slug"] for row in rows}


def test_two_dominant_races_each_get_their_patron(owner_client, owner, srd_loaded):
    for seed in range(20):
        town = make_town(owner, seed, ["half-orc", "dwarf"], population=300,
                         parameters={"homogeneity": 0})
        rows, _ = deity_rows(owner_client, town)

        assert {"gruumsh", "moradin"} <= {row["slug"] for row in rows}


def test_a_human_settlement_has_no_racial_patron(owner_client, owner, srd_loaded):
    for seed in range(10):
        rows, _ = deity_rows(owner_client, make_town(owner, seed, ["human"]))

        assert not any(row["patron"] for row in rows)


def test_patrons_do_not_break_the_follower_totals(owner_client, owner, srd_loaded):
    for seed in range(10):
        rows, total = deity_rows(owner_client, make_town(owner, seed, ["half-orc"]))

        assert sum(row["count"] for row in rows) == total
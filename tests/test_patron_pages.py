import pytest
from django.test import Client
from django.urls import reverse

from engine.faiths import PATRON_SHARE
from rules.models import Deity, Race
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


def test_humans_bring_no_racial_patron(owner_client, owner, srd_loaded):
    # Humans have no racial patron of their own. A human town can still have
    # patrons, but only those of minority races at the patron share or more
    # (the seed varies the dominant share, so a minority can reach it).
    affinities = dict(Deity.objects.values_list("slug", "racial_affinity"))
    for seed in range(10):
        town = make_town(owner, seed, ["human"])
        context = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).context
        population = town.population
        sizeable = {
            row["slug"] for row in context["race_rows"]
            if row["count"] / population >= PATRON_SHARE
        }

        for row in context["deity_rows"]:
            if row["patron"]:
                tied = set(affinities[row["slug"]])
                assert "human" not in tied
                assert tied & (sizeable - {"human"})


def test_patrons_do_not_break_the_follower_totals(owner_client, owner, srd_loaded):
    for seed in range(10):
        rows, total = deity_rows(owner_client, make_town(owner, seed, ["half-orc"]))

        assert sum(row["count"] for row in rows) == total
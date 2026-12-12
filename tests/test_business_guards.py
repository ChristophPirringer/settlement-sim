"""Guards at businesses that deal in valuables (engine/employment.py,
world/generation.py)."""
import json
import random
from pathlib import Path
from statistics import mean

import pytest
from django.urls import reverse

from engine.employment import guard_count, validate_guards
from world.models import Person

DATA = Path(__file__).resolve().parent.parent / "rules" / "data" / "srd"
BUSINESSES = {b["slug"]: b for b in json.loads((DATA / "businesses.json").read_text(encoding="utf-8"))}


def test_valuable_trades_have_guards_and_ordinary_ones_none():
    for slug in ("banks", "moneychangers", "trading-houses", "warehouses", "magic-shops", "jewelers"):
        assert BUSINESSES[slug]["guards"]["count"][1] >= 1, slug
    for slug in ("bakers", "shoemakers", "tailors", "shrines"):
        assert not BUSINESSES[slug]["guards"], slug
    for business in BUSINESSES.values():
        validate_guards(business["guards"])


@pytest.mark.parametrize("guards", [
    "two", {"count": [3, 1]}, {"count": [-1, 2]}, {"count": [1]}, {"count": [1, 2], "profession": ""},
])
def test_broken_guards_are_refused(guards):
    with pytest.raises(ValueError):
        validate_guards(guards)


def test_more_guards_when_doing_well_and_in_wealthy_places():
    def average(fortune, wealth):
        return mean(guard_count(random.Random(seed), [2, 6], fortune, wealth) for seed in range(300))
    assert average(2, 50) > average(0, 50) > average(-2, 50)
    assert average(0, 100) > average(0, 0)
    assert guard_count(random.Random(1), [0, 0], 2, 100) == 0


# Generated guards ----------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Coffers", 3000, 41, parameters={"wealth": 85, "trade_access": 80})


pytestmark = pytest.mark.django_db


def test_businesses_with_valuables_employ_guards(town):
    guarded = town.businesses.filter(business_type__guards__has_key="count").select_related("business_type")
    assert guarded.exists()
    guards = Person.objects.filter(workplace__in=guarded, profession__slug__in=("guard", "caravan-guard",
                                                                                "temple-guard"))
    assert guards.count() >= guarded.count() * 0.5
    # Guards are mostly fighting men and women.
    martial = guards.filter(character_class__slug__in=("warrior", "fighter", "barbarian", "paladin", "ranger"))
    assert martial.count() >= 0.6 * guards.count()
    # Ordinary trades have none.
    assert not Person.objects.filter(settlement=town, workplace__business_type__slug="bakers",
                                     profession__slug="guard").exists()


def test_the_business_and_rules_pages_show_the_guards(client, town):
    client.force_login(town.owner)
    guard = Person.objects.filter(settlement=town, profession__slug="guard").select_related("workplace").first()
    html = client.get(reverse("world:business_detail", args=[town.pk, guard.workplace.pk])).content.decode()
    assert guard.full_name in html and "Guard" in html
    html = client.get(reverse("rules:business_detail", args=["banks"])).content.decode()
    assert "Guards" in html and "on top of the staff" in html

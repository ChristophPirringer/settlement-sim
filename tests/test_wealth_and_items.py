"""Wealth by level, and the SRD equipment (rules.Item)."""
import random
import statistics

import pytest
from django.urls import reverse

from engine.wealth import NPC_GEAR_VALUE, expected_wealth, gear_value, roll_wealth
from rules.models import CharacterClass, Item, ItemCategory

pytestmark = pytest.mark.django_db


# --- wealth --------------------------------------------------------------------

def test_gear_value_follows_the_dmg_table_and_keeps_growing():
    assert gear_value(1) == 900 and gear_value(20) == 220_000
    assert [gear_value(level) for level in range(1, 21)] == sorted(NPC_GEAR_VALUE.values())
    assert gear_value(21) > gear_value(20)
    assert gear_value(0) == 0


def test_wealth_varies_around_the_expected_value():
    rolls = [roll_wealth(random.Random(seed), 5, 0.35) for seed in range(2000)]
    expected = expected_wealth(5, 0.35)
    assert statistics.median(rolls) == pytest.approx(expected, rel=0.08)
    assert min(rolls) < expected < max(rolls)
    assert all(roll >= 1 for roll in rolls)


def test_owners_have_more():
    assert expected_wealth(3, 0.1, owner=True) == pytest.approx(1.5 * expected_wealth(3, 0.1))


def test_npc_classes_own_less_than_adventuring_classes(srd_loaded):
    factors = dict(CharacterClass.objects.values_list("slug", "wealth_factor"))
    assert factors["commoner"] < factors["warrior"] < factors["expert"] <= factors["aristocrat"]
    assert factors["fighter"] == factors["wizard"] == 1.0


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Coinwell", 600, 8)


def test_everyone_living_here_has_wealth_by_class_and_level(town):
    people = list(town.people.select_related("character_class"))
    assert all(person.wealth_gp >= 1 for person in people)
    commoners = [p.wealth_gp for p in people if p.character_class.slug == "commoner" and p.level == 1]
    assert 30 <= statistics.median(commoners) <= 200  # about 90 gp
    by_level = {}
    for person in people:
        if person.character_class.slug == "commoner":
            by_level.setdefault(person.level, []).append(person.wealth_gp)
    if 1 in by_level and 3 in by_level:
        assert statistics.median(by_level[3]) > statistics.median(by_level[1])


def test_light_records_own_nothing(town):
    from world.models import Person
    assert set(Person.records.filter(settlement=town).exclude(presence="resident")
               .values_list("wealth_gp", flat=True)) <= {0}


def test_the_sheet_shows_wealth(town, client):
    client.force_login(town.owner)
    person = town.people.first()
    html = client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert ">Wealth<" in html


# --- equipment -----------------------------------------------------------------

def test_the_srd_equipment_is_loaded(srd_loaded):
    counts = {category: Item.objects.filter(category=category).count()
              for category in ItemCategory.values}
    assert all(counts.values()), counts
    assert counts["weapon"] > 60 and counts["poison"] == 28 and counts["armor"] == 12


def test_weapons_armor_and_poisons_have_their_numbers(srd_loaded):
    longsword = Item.objects.get(slug="longsword")
    assert longsword.cost_cp == 1500 and longsword.cost_display == "15 gp"
    assert longsword.stats["damage_medium"] == "1d8" and longsword.stats["proficiency"] == "martial"
    assert longsword.weight_display == "4 lb."
    plate = Item.objects.get(slug="full-plate")
    assert (plate.stats["armor_bonus"], plate.stats["max_dex"], plate.stats["check_penalty"],
            plate.stats["spell_failure"]) == (8, 1, -6, 35)
    lotus = Item.objects.get(slug="black-lotus-extract")
    assert lotus.stats["delivery"] == "contact" and lotus.stats["save_dc"] == 20
    assert Item.objects.get(slug="candle").cost_display == "1 cp"
    assert Item.objects.get(slug="spell-3rd-level").cost_display == "Caster level x 30 gp"
    assert set(Item.objects.get(slug="arrows-20").stats["used_with"]) >= {"longbow", "shortbow"}


def test_every_item_has_a_price_and_a_weight_of_some_kind(srd_loaded):
    for item in Item.objects.all():
        assert item.cost_cp is not None or item.cost_text, item.slug
        assert item.weight_lb is not None or item.weight_text, item.slug


def test_the_equipment_pages_show(member_client, srd_loaded):
    page = member_client.get(reverse("rules:item_list"))
    assert page.status_code == 200 and "Longsword" in page.content.decode()
    weapons = member_client.get(reverse("rules:item_list") + "?category=weapon").content.decode()
    assert "Longsword" in weapons and "Full plate" not in weapons
    detail = member_client.get(reverse("rules:item_detail", args=["longbow"])).content.decode()
    assert "Arrows (20)" in detail and "100 ft." in detail


def test_items_can_be_edited_in_the_rules_editor(srd_loaded):
    from rules.editor import KINDS
    from rules.reset import FILES
    assert KINDS["items"].model is Item
    assert (Item, "items.json") in FILES

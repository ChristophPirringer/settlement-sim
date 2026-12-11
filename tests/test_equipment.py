"""Equipment and personal items of each inhabitant (engine/equipment.py)."""
import random

import pytest
from django.urls import reverse

from engine.equipment import (
    can_use_weapon, can_wear, choose_personal_items, job_tools, meets, weapon_slug,
)
from rules.models import Item, PersonalItem
from world.generation import item_catalog, personal_item_catalog
from world.sheet import equipment_summary, sheet_warnings

pytestmark = pytest.mark.django_db

ALWAYS_ARMED = {"warrior", "fighter", "barbarian", "paladin", "ranger", "rogue", "cleric", "druid"}


@pytest.fixture(scope="module")
def town(make_town):
    """A larger town, so that the adventuring classes are there too."""
    return make_town("Gearford", 2500, 21, parameters={"magic": 100, "religiosity": 80})


@pytest.fixture(scope="module")
def people(town, django_db_blocker):
    with django_db_blocker.unblock():
        people = list(town.people.select_related("character_class", "profession", "race", "deity"))
        items = {item.slug: item for item in Item.objects.all()}
    return people, items


def _owned(person, items, category):
    return [e for e in person.equipment if items[e["slug"]].category == category]


def test_everyone_is_dressed_and_spends_no_more_than_they_have(people):
    people, items = people
    for person in people:
        assert _owned(person, items, "clothing"), person.number
        value = sum((items[e["slug"]].cost_cp or 0) * e["count"] for e in person.equipment)
        value += sum(30000 if items[e["slug"]].category == "weapon" else 15000
                     for e in person.equipment if e.get("masterwork"))
        assert value <= person.wealth_gp * 100, person.number


def test_never_more_than_one_armor_or_shield(people):
    people, items = people
    for person in people:
        assert sum(e["count"] for e in _owned(person, items, "armor")) <= 1
        assert sum(e["count"] for e in _owned(person, items, "shield")) <= 1


def test_warriors_and_other_fighting_classes_are_armed(people):
    people, items = people
    fighters = [p for p in people if p.character_class.slug in ALWAYS_ARMED]
    assert len(fighters) > 20
    for person in fighters:
        assert _owned(person, items, "weapon"), (person.number, person.character_class.slug)


def test_druids_wear_no_metal_and_good_people_carry_no_poison(people):
    people, items = people
    for person in people:
        if person.character_class.slug == "druid":
            for entry in _owned(person, items, "armor") + _owned(person, items, "shield"):
                assert not items[entry["slug"]].stats.get("metal"), entry
        if person.alignment[1:] == "G":
            assert not _owned(person, items, "poison"), person.number


def test_craftsmen_have_their_tools(people, srd_loaded):
    """Whoever works a Craft skill owns the tools of the job (all can afford them)."""
    people, _items = people
    catalog = item_catalog()
    crafters = [p for p in people if p.profession
                and any(skill.startswith("Craft") for skill in p.profession.skills)]
    assert len(crafters) > 50
    for person in crafters:
        profession = person.profession
        tools = job_tools({"skills": profession.skills, "category": profession.category,
                           "tools": profession.tools}, catalog)
        slugs = {e["slug"].replace("-masterwork", "") for e in person.equipment}
        if "alchemists-lab" in tools and "alchemists-lab" not in slugs:
            tools = [("artisans-tools" if t == "alchemists-lab" else t) for t in tools]
        missing = [t for t in tools if t not in slugs and catalog[t]["category"] != "weapon"]
        assert not missing, (profession.slug, missing, sorted(slugs))


def test_classes_use_only_what_they_are_proficient_with(people):
    people, _items = people
    for person in people:
        assert sheet_warnings(person) == [], (person.number, sheet_warnings(person))


def test_some_have_armor_mounts_and_masterwork(people):
    people, items = people
    assert any(_owned(p, items, "armor") for p in people)
    assert any(_owned(p, items, "mount") for p in people)
    assert any(e.get("masterwork") for p in people for e in p.equipment)


def test_everyone_has_one_to_three_personal_items_they_qualify_for(people):
    people, _items = people
    catalog = {item.slug: item for item in PersonalItem.objects.all()}
    for person in people:
        assert 1 <= len(person.personal_items) <= 3
        for entry in person.personal_items:
            assert "{" not in entry["detail"]
            if catalog[entry["slug"]].conditions.get("deity"):
                assert person.deity_id, (person.number, entry)


def test_the_sheet_shows_equipment_coins_and_personal_items(town, client):
    client.force_login(town.owner)
    person = town.people.first()
    html = client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert ">Equipment<" in html and "Coins and savings" in html and ">Personal items<" in html
    summary = equipment_summary(person)
    assert summary["coins_cp"] == person.wealth_gp * 100 - summary["total_cp"]


def test_hand_edited_equipment_is_checked(town):
    person = town.people.filter(character_class__slug="wizard").first() or \
        town.people.filter(character_class__slug="commoner").first()
    person.equipment = [{"slug": "full-plate", "count": 1}, {"slug": "chain-shirt", "count": 1},
                        {"slug": "black-lotus-extract", "count": 1}]
    person.alignment = "LG"
    warnings = " ".join(sheet_warnings(person))
    assert "Full plate" in warnings and "only one can be worn" in warnings
    assert "would not carry poison" in warnings


# --- the engine ------------------------------------------------------------------

def test_weapon_names_find_their_items(srd_loaded):
    catalog = item_catalog()
    assert weapon_slug("Short sword", catalog) == "sword-short"
    assert weapon_slug("Heavy pick or claw", catalog) == "pick-heavy"
    assert weapon_slug("longsword", catalog) == "longsword"
    assert weapon_slug("Mace", catalog) == "mace-heavy"
    assert weapon_slug("Orc double axe", catalog) == "axe-orc-double"


def test_proficiency_rules(srd_loaded):
    catalog = item_catalog()
    druid = {"weapons": ["scimitar"], "armor": ["light", "medium"], "shields": "wooden", "metal_armor": False}
    assert can_wear(catalog["hide"], druid) and not can_wear(catalog["chain-shirt"], druid)
    assert can_wear(catalog["shield-heavy-wooden"], druid) and not can_wear(catalog["shield-heavy-steel"], druid)
    assert not can_wear(catalog["shield-tower"], druid)
    assert can_use_weapon("scimitar", catalog["scimitar"], druid)
    assert not can_use_weapon("longsword", catalog["longsword"], druid)
    assert can_use_weapon("waraxe-dwarven", catalog["waraxe-dwarven"], {"weapons": ["martial"]},
                          ["waraxe-dwarven"])


def test_job_tools_come_from_the_skills(srd_loaded):
    catalog = item_catalog()
    assert "artisans-tools" in job_tools({"skills": ["Craft (pottery)"], "category": "craft"}, catalog)
    assert "healers-kit" in job_tools({"skills": ["Heal"], "category": "healing"}, catalog)
    assert "pick-miners" in job_tools({"skills": ["Profession (miner)"], "category": "labour"}, catalog)
    assert job_tools({"skills": ["Heal"], "tools": ["spyglass"]}, catalog) == ["spyglass"]


def test_personal_item_conditions(srd_loaded):
    assert meets({"deity": True}, {"deity": "Pelor"}) and not meets({"deity": True}, {"deity": ""})
    assert not meets({"alignments": ["LE"]}, {"alignment": "LG"})
    assert not meets({"min_wealth": 100}, {"wealth_gp": 50})
    catalog = personal_item_catalog()
    person = {"class": "commoner", "alignment": "N", "deity": "", "wealth_gp": 50, "level": 1,
              "age_group": "adult", "sex": "female", "category": "farming", "race": "human"}
    for seed in range(30):
        for entry in choose_personal_items(random.Random(seed), person, catalog):
            assert not catalog[entry["slug"]]["conditions"].get("deity")

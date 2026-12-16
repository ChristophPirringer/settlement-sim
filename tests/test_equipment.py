"""Equipment and personal items of each inhabitant (engine/equipment.py)."""
import random

import pytest
from django.urls import reverse

from engine.equipment import (
    can_use_weapon, can_wear, choose_personal_items, job_tools, meets, weapon_slug,
)
from rules.models import Item, PersonalItem
from world.details import item_catalog, personal_item_catalog
from world.sheet import equipment_summary, recompute, sheet_warnings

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


# Magic items -----------------------------------------------------------------

def test_no_magic_item_is_worth_more_than_half_the_wealth(people):
    from engine.equipment import entry_value_cp
    from world.sheet import item_info

    people, items = people
    for person in people:
        cap = (person.wealth_gp or 0) * 100 * 0.5
        for entry in person.equipment:
            item = items[entry["slug"]]
            if item.category == "magic" or entry.get("enhancement"):
                assert entry_value_cp(entry, item_info(item)) <= cap, (person, entry)


def test_the_wealthy_own_magic_items_and_wear_no_more_than_two_rings(people):
    people, items = people
    with_magic = [p for p in people if any(items[e["slug"]].category == "magic" for e in p.equipment)]
    assert with_magic, "a magic-rich town of 2500 has magic items"
    poor = [p for p in people if (p.wealth_gp or 0) < 50]
    assert not any(p in with_magic for p in poor), "below 50 gp, no magic at all"
    rich = [p for p in people if (p.wealth_gp or 0) >= 2000]
    assert sum(p in with_magic for p in rich) > len(rich) / 2
    for person in people:
        rings = sum(e.get("count", 1) for e in person.equipment if items[e["slug"]].group == "ring"
                    and items[e["slug"]].category == "magic")
        assert rings <= 2, person


def test_scrolls_and_wands_belong_to_spellcasters(people):
    people, items = people
    for person in people:
        spell_items = [e for e in person.equipment if items[e["slug"]].category == "magic"
                       and items[e["slug"]].group in ("scroll", "wand")]
        if spell_items:
            recompute(person)  # spells per day are worked out, not stored
            assert person.spellcasting, (person, spell_items)


def test_enhancement_is_checked_on_hand_edits(town):
    person = town.people.filter(character_class__slug="warrior").first()
    person.equipment = person.equipment + [{"slug": "longsword", "count": 1, "enhancement": 7},
                                           {"slug": "peasants-outfit", "count": 1, "enhancement": 1}]
    warnings = " ".join(sheet_warnings(person))
    assert "enhancement" in warnings.lower()


# Languages --------------------------------------------------------------------

def test_language_rules():
    from engine.languages import choose_languages

    rng = random.Random(1)
    assert choose_languages(rng, ["Common", "Elven"], ["Orc", "Gnoll"], 0) == ["Common", "Elven"]
    assert choose_languages(rng, ["Common"], ["Orc", "Gnoll"], 5) [:1] == ["Common"]
    assert len(choose_languages(rng, ["Common"], ["Orc", "Gnoll"], 5)) == 3   # only two to learn
    assert "Druidic" in choose_languages(rng, ["Common"], [], 0, "druid")
    assert choose_languages(rng, ["Common"], [], 1, "wizard") == ["Common", "Draconic"]


def test_everyone_speaks_common_plus_a_language_per_intelligence_point(people):
    from engine.abilities import modifier

    people, _items = people
    for person in people:
        assert person.languages[0] == "Common"
        assert set(person.race.languages) <= set(person.languages)
        extra = len(person.languages) - len(person.race.languages) - (
            person.character_class.slug == "druid" if person.character_class else 0)
        assert extra <= max(0, modifier(person.int_score)), person


def test_bonus_languages_favour_the_spouse_then_prominent_races():
    from engine.languages import choose_languages

    bonus = ["Elven", "Dwarven", "Orc", "Gnome", "Giant", "Goblin", "Draconic", "Sylvan"]
    picks = {"Elven": 0, "Dwarven": 0, "other": 0}
    for seed in range(3000):
        language = choose_languages(random.Random(seed), ["Common"], bonus, 1,
                                    spouse=["Common", "Elven"], prominent=["Dwarven"])[1]
        picks[language if language in picks else "other"] += 1
    # Spouse 8 : prominent 3 : each of the six others 1.
    assert picks["Elven"] > picks["Dwarven"] > picks["other"] / 6
    assert 0.38 < picks["Elven"] / 3000 < 0.5


def test_the_spouse_language_is_allowed_off_the_bonus_list():
    from engine.languages import choose_languages

    learned = set()
    for seed in range(200):
        spoken = choose_languages(random.Random(seed), ["Common", "Dwarven"], ["Giant", "Orc"], 1,
                                  spouse=["Common", "Elven", "Druidic"], prominent=["Halfling"])
        assert len(spoken) == 3
        learned.add(spoken[2])
    # Elven (the spouse's) comes in though the dwarf list lacks it; a
    # prominent race's language and Druidic do not.
    assert learned == {"Elven", "Giant", "Orc"}


def _profile(cls, level, wealth, **changes):
    return {"class": cls, "level": level, "alignment": "N", "wealth_gp": wealth, "owner": False, "size": "medium", "race": "human",
            "sex": "male", "age_group": "adult", "str_mod": 1, "str_score": 13, "dex_mod": 2, "category": "", "profession": "",
            "profession_name": "", "skills": [], "tools": [], "deity": "", "deity_weapon": None, "focus_weapons": [], "race_weapons": [],
            "married": False, "widowed": False, "partner": "", "spellcaster": False, "magic": {"kind": None, "castable": []},
            "key_ability": None, **changes}


def test_from_third_level_armor_is_certain_and_little_coin_is_left(srd_loaded):
    from engine.equipment import choose_equipment, entry_value_cp, kept_share
    from engine.rng import make_rng
    from engine.wealth import gear_value
    from rules.models import CharacterClass
    catalog = item_catalog()
    settings = {c.slug: c.equipment or {} for c in CharacterClass.objects.all()}
    assert kept_share(3) == pytest.approx(0.10) and kept_share(15) == kept_share(20) == pytest.approx(0.20)
    for cls in ("warrior", "ranger", "bard", "cleric", "rogue"):
        for level in (3, 7, 15):
            for i in range(25):
                wealth = gear_value(level)
                items = choose_equipment(make_rng(i, "equipment", level), _profile(cls, level, wealth), settings[cls], catalog)
                assert any(catalog[e["slug"]]["category"] == "armor" for e in items), (cls, level, i)
                left = 1 - sum(entry_value_cp(e, catalog[e["slug"]]) for e in items) / (wealth * 100)
                assert kept_share(level) - 0.001 <= left <= kept_share(level) + 0.1, (cls, level, left)
    # At 1st level, and for merchants and courtiers, armor stays a matter of chance.
    for cls, level in (("ranger", 1), ("expert", 5), ("aristocrat", 5)):
        armored = sum(any(catalog[e["slug"]]["category"] == "armor" for e in choose_equipment(
            make_rng(i, "equipment", 1), _profile(cls, level, gear_value(level)), settings[cls], catalog)) for i in range(200))
        assert armored < 190, cls


def test_archers_carry_a_buckler(srd_loaded):
    from engine.equipment import choose_equipment
    from engine.rng import make_rng
    catalog = item_catalog()
    from rules.models import CharacterClass
    ranger = {**CharacterClass.objects.get(slug="ranger").equipment, "preferred": {"longbow": 1}}  # a bow as the main weapon
    found = [choose_equipment(make_rng(i, "equipment", 0), _profile("ranger", 5, 4300), ranger, catalog) for i in range(60)]
    archers = [items for items in found if next(e["slug"] for e in items if catalog[e["slug"]]["category"] == "weapon") == "longbow"]  # the main weapon
    assert archers and sum(any(e["slug"] == "buckler" for e in items) for items in archers) > len(archers) / 2
    assert not any(e["slug"].startswith("shield-") for items in archers for e in items)

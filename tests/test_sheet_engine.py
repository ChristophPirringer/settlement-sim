"""The character sheet numbers (engine/character_sheet.py), from the SRD item data."""
import json
from pathlib import Path

import pytest

from engine.abilities import ABILITIES
from engine.character_sheet import build_sheet, carrying_capacity, iterative, reduced_speed

DATA = Path(__file__).resolve().parent.parent / "rules" / "data" / "srd"
CATALOG = {
    item["slug"]: item
    for name in ("items.json", "magic_items.json")
    for item in json.loads((DATA / name).read_text(encoding="utf-8"))
}


def sheet(level=1, bab=1, saves=(2, 0, 0), scores=None, size="medium", effects=(), equipment=(),
          feats=(), class_slug="fighter", skills=None, base_speed=30, **extra):
    person = {
        "level": level, "class_slug": class_slug, "bab": bab, "saves": saves,
        "scores": dict({ability: 10 for ability in ABILITIES}, **(scores or {})),
        "size": size, "base_speed": base_speed, "hit_points": 10, "effects": list(effects),
        "feats": list(feats), "skills": skills or {}, "class_skill": lambda name: False,
        "equipment": list(equipment), "coins_cp": 0, "languages": ["Common"], "spellcasting": {},
        **extra,
    }
    return build_sheet(person, CATALOG)


def attack(result, slug):
    return next(row for row in result["attacks"] if row["slug"] == slug)


def test_a_plain_person():
    result = sheet()

    assert result["ac"]["total"] == 10 and result["ac"]["touch"] == 10 and result["ac"]["flat_footed"] == 10
    assert [save["total"] for save in result["saves"]] == [2, 0, 0]
    assert result["initiative"]["total"] == 0
    assert result["grapple"]["total"] == 1
    assert result["speed"] == 30
    assert attack(result, "unarmed-strike")["attack"] == "+1"
    assert attack(result, "unarmed-strike")["damage"] == "1d3"


def test_ability_modifiers_feed_the_numbers():
    result = sheet(scores={"str": 16, "dex": 14, "con": 12, "wis": 8})

    assert [save["total"] for save in result["saves"]] == [3, 2, -1]
    assert result["ac"]["total"] == 12 and result["initiative"]["total"] == 2
    assert attack(result, "unarmed-strike")["attack"] == "+4"
    assert attack(result, "unarmed-strike")["damage"] == "1d3+3"


def test_size_changes_ac_attack_and_grapple():
    small = sheet(size="small")

    assert small["ac"]["total"] == 11
    assert attack(small, "unarmed-strike")["attack"] == "+2"
    assert attack(small, "unarmed-strike")["damage"] == "1d2"
    assert small["grapple"]["total"] == 1 - 4


def test_only_effects_without_a_condition_count():
    result = sheet(effects=[
        {"target": "save.all", "bonus": 1, "type": "racial"},
        {"target": "save.all", "bonus": 2, "type": "morale", "condition": "fear"},
    ])

    assert [save["total"] for save in result["saves"]] == [3, 1, 1]
    assert any("fear" in text for text in result["conditional"])


def test_effects_follow_the_stacking_rule():
    natural = [{"target": "ac", "bonus": 3, "type": "natural_armor"},
               {"target": "ac", "bonus": 2, "type": "natural_armor"}]
    dodge = [{"target": "ac", "bonus": 1, "type": "dodge"}, {"target": "ac", "bonus": 1, "type": "dodge"}]

    assert sheet(effects=natural)["ac"]["total"] == 13
    assert sheet(effects=dodge)["ac"]["total"] == 12


def test_armor_and_shield_add_to_ac_and_cap_dexterity():
    result = sheet(scores={"dex": 18}, equipment=[
        {"slug": "full-plate", "count": 1}, {"slug": "shield-heavy-wooden", "count": 1}])

    ac = result["ac"]
    assert (ac["armor"], ac["shield"], ac["dex"]) == (8, 2, 1)
    assert ac["total"] == 10 + 8 + 2 + 1
    assert ac["touch"] == 11 and ac["flat_footed"] == 20
    assert result["speed"] == 20                 # heavy armor
    assert result["check_penalty"] == -6 - 2
    assert result["spell_failure"] == 35 + 15
    assert result["armor"]["name"] == "Full plate"


def test_the_armor_check_penalty_reaches_the_skills():
    result = sheet(equipment=[{"slug": "chain-shirt", "count": 1}], skills={"Climb": 2, "Swim": 1})
    rows = {row["name"]: row for row in result["skills"]}

    assert rows["Climb"]["total"] == 2 - 2
    assert rows["Swim"]["total"] == 1 - 4        # double for Swim


def test_masterwork_and_enhancement():
    plain = sheet(equipment=[{"slug": "chain-shirt", "count": 1}])
    better = sheet(equipment=[{"slug": "chain-shirt", "count": 1, "enhancement": 2},
                              {"slug": "longsword", "count": 1, "masterwork": True},
                              {"slug": "dagger", "count": 1, "enhancement": 1}])

    assert better["ac"]["armor"] == plain["ac"]["armor"] + 2
    assert better["check_penalty"] == plain["check_penalty"] + 1
    assert attack(better, "longsword")["attack"] == "+2"
    assert attack(better, "dagger")["attack"] == "+2" and attack(better, "dagger")["damage"] == "1d4+1"


def test_bracers_do_not_stack_with_armor():
    both = sheet(equipment=[{"slug": "leather", "count": 1}, {"slug": "bracers-of-armor-2", "count": 1}])

    assert both["ac"]["armor"] == 2


def test_magic_items_add_their_bonuses_and_only_two_rings_work():
    result = sheet(equipment=[
        {"slug": "ring-of-protection-1", "count": 1}, {"slug": "ring-of-protection-2", "count": 1},
        {"slug": "ring-of-protection-3", "count": 1}, {"slug": "cloak-of-resistance-2", "count": 1}])

    assert result["ac"]["deflection"] == 3      # the two dearest rings; deflection does not stack
    assert [save["magic"] for save in result["saves"]] == [2, 2, 2]


def test_iterative_attacks_and_two_handed_strength():
    result = sheet(level=11, bab=11, scores={"str": 14}, equipment=[{"slug": "greatsword", "count": 1}])

    assert attack(result, "greatsword")["attack"] == "+13/+8/+3"
    assert attack(result, "greatsword")["damage"] == "2d6+3"
    assert iterative(20, 20) == "+20/+15/+10/+5"


def test_weapon_feats():
    feats = [{"slug": "weapon-focus", "choice": "longsword"},
             {"slug": "weapon-specialization", "choice": "longsword"},
             {"slug": "weapon-finesse", "choice": None}]
    result = sheet(scores={"dex": 16}, feats=feats,
                   equipment=[{"slug": "longsword", "count": 1}, {"slug": "rapier", "count": 1}])

    assert attack(result, "longsword")["attack"] == "+2" and attack(result, "longsword")["damage"] == "1d8+2"
    assert attack(result, "rapier")["attack"] == "+4"   # finesse: Dex


def test_non_proficiency_costs_four():
    result = sheet(equipment=[{"slug": "longsword", "count": 1}], proficient=lambda slug, item: False)

    assert attack(result, "longsword")["attack"] == "-3"
    assert "not proficient" in attack(result, "longsword")["notes"]


def test_thrown_weapons_add_strength_bows_do_not():
    result = sheet(scores={"str": 14, "dex": 12}, equipment=[
        {"slug": "javelin", "count": 2}, {"slug": "longbow", "count": 1}])

    assert attack(result, "javelin")["attack"] == "+2" and attack(result, "javelin")["damage"] == "1d6+2"
    assert attack(result, "longbow")["damage"] == "1d8"


def test_a_monk_fights_unarmed_and_adds_wisdom_to_ac():
    result = sheet(level=5, bab=3, class_slug="monk", scores={"wis": 14})

    assert result["ac"]["misc"] == 2 + 1
    assert attack(result, "unarmed-strike")["damage"] == "1d8"
    assert "nonlethal" not in attack(result, "unarmed-strike")["notes"]
    assert result["speed"] == 40


def test_load_slows_and_caps_dexterity():
    light, medium, heavy = carrying_capacity(10, "medium")
    assert (light, medium, heavy) == (33, 66, 100)
    result = sheet(scores={"dex": 16}, equipment=[{"slug": "chain-shirt", "count": 2}])  # 50 lb

    assert result["load"] == "medium"
    assert result["ac"]["dex"] == 3 and result["check_penalty"] <= -3
    assert result["speed"] == 20
    assert reduced_speed(20) == 15


def test_dwarves_keep_their_speed_in_armor():
    result = sheet(base_speed=20, armor_speed_unaffected=True, equipment=[{"slug": "full-plate", "count": 1}])

    assert result["speed"] == 20


def test_the_worn_outfit_weighs_nothing():
    result = sheet(equipment=[{"slug": "peasants-outfit", "count": 1}, {"slug": "longsword", "count": 1}])

    assert result["weight"] == 4


@pytest.mark.parametrize("cp, expected", [
    (0, {"pp": 0, "gp": 0, "sp": 0, "cp": 0}),
    (1234, {"pp": 0, "gp": 12, "sp": 3, "cp": 4}),
    (250000, {"pp": 250, "gp": 0, "sp": 0, "cp": 0}),
])
def test_money_in_coins(cp, expected):
    assert sheet(coins_cp=cp)["money"] == expected

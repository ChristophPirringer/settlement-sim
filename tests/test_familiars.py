"""Familiars: who has one, which one, its numbers from the master, the
Improved Familiar feat, the pages; damage rolls on the character sheet."""
import json
import random

import pytest
from django.urls import reverse

from engine.familiars import (
    FAMILIAR_CHANCE, armor_and_int, can_have_familiar, choose_familiar, compatible, familiar_block,
    validate_familiar,
)
from engine.feats import NEVER_CHOSEN, Character, meets
from rules.management.commands.load_srd import DATA_DIR
from world.models import Person

DATA = json.loads((DATA_DIR / "familiars.json").read_text(encoding="utf-8"))
BY_SLUG = {entry["slug"]: entry for entry in DATA}
CHOICES = {entry["slug"]: entry for entry in DATA}


def test_the_familiar_data_has_the_srd_familiars_and_is_valid():
    standard = {e["slug"] for e in DATA if not e["improved"]}
    improved = {e["slug"]: (e["arcane_level"], e["alignment"]) for e in DATA if e["improved"]}
    assert standard == {"bat", "cat", "hawk", "lizard", "owl", "rat", "raven", "tiny-viper", "toad", "weasel"}
    assert improved == {"shocker-lizard": (5, "N"), "stirge": (5, "N"), "formian-worker": (7, "LN"),
                        "imp": (7, "LE"), "pseudodragon": (7, "NG"), "quasit": (7, "CE")}
    for entry in DATA:
        validate_familiar(entry)
        assert entry["abilities"]["int"] is not None
    # The stat blocks are the SRD's.
    cat = BY_SLUG["cat"]
    assert (cat["size"], cat["ac"], cat["grapple"]) == ("Tiny", 14, -12)
    assert cat["attacks"][0] == {"name": "claws", "count": 2, "bonus": 4, "kind": "melee", "damage": "1d2-4"}
    assert BY_SLUG["imp"]["saves"] == {"fort": 3, "ref": 6, "will": 4}
    assert any(a["name"] == "Poison (Ex)" for a in BY_SLUG["tiny-viper"]["special_abilities"])
    with pytest.raises(ValueError):
        validate_familiar(dict(cat, alignment="XX"))
    with pytest.raises(ValueError):
        validate_familiar(dict(cat, saves={"fort": 1}))


def test_alignment_within_one_step_on_each_axis():
    assert compatible("LG", "N") and compatible("CE", "N") and compatible("N", "LE")
    assert compatible("LN", "LE") and compatible("NG", "LN")
    assert not compatible("LG", "LE") and not compatible("CG", "LE") and not compatible("NG", "CE")
    assert compatible("CE", "")


def test_who_can_call_a_familiar():
    assert can_have_familiar("wizard", 1) and can_have_familiar("sorcerer", 1)
    assert not can_have_familiar("adept", 1) and can_have_familiar("adept", 2)
    assert not can_have_familiar("fighter", 10)


def test_choosing_a_familiar():
    rng = random.Random(4)
    for _ in range(50):
        assert choose_familiar(rng, "fighter", 5, "N", (), set(), CHOICES) is None
        assert choose_familiar(rng, "adept", 1, "N", (), set(), CHOICES) is None
        slug = choose_familiar(rng, "wizard", 3, "N", (), set(), CHOICES)
        assert slug is None or not CHOICES[slug]["improved"]
    # Most wizards have one.
    picks = [choose_familiar(random.Random(i), "wizard", 1, "N", (), set(), CHOICES) for i in range(400)]
    share = sum(1 for p in picks if p) / len(picks)
    assert abs(share - FAMILIAR_CHANCE["wizard"]) < 0.06
    # With the feat: always an improved one that fits level and alignment.
    for i in range(100):
        slug = choose_familiar(random.Random(i), "sorcerer", 5, "LG", {"improved-familiar"}, set(), CHOICES)
        assert slug in ("shocker-lizard", "stirge")
        slug = choose_familiar(random.Random(i), "wizard", 9, "CE", {"improved-familiar"}, set(), CHOICES)
        assert CHOICES[slug]["improved"] and slug not in ("formian-worker", "pseudodragon")
        assert compatible("CE", CHOICES[slug]["alignment"])
    # The settlement's tags favour fitting familiars.
    marsh = sum(choose_familiar(random.Random(i), "wizard", 1, "N", (), {"marsh"}, CHOICES) == "toad"
                for i in range(600))
    plain = sum(choose_familiar(random.Random(i), "wizard", 1, "N", (), set(), CHOICES) == "toad"
                for i in range(600))
    assert marsh > plain


def test_the_familiar_s_numbers_follow_its_master():
    assert armor_and_int(1) == (1, 6) and armor_and_int(5) == (3, 8) and armor_and_int(20) == (10, 15)
    master = {"level": 5, "hp": 23, "bab": 2, "saves": {"fort": 1, "ref": 1, "will": 4},
              "skills": {"Spot": 8, "Knowledge (arcana)": 8, "Craft (pottery)": 1}}
    block = familiar_block(dict(BY_SLUG["cat"], description=""), master)
    assert block["hp"] == 11
    assert block["ac"] == 14 + 3
    assert block["bab"] == 2 and block["grapple"] == -12 + 2
    assert [a["bonus"] for a in block["attacks"]] == [6, 1]
    saves = {s["key"]: s["total"] for s in block["saves"]}
    # Will: own base 0 (+1 Wis), the master's 4 is better.
    assert saves == {"fort": 2, "ref": 4, "will": 5}
    assert next(a for a in block["abilities"] if a["key"] == "int")["score"] == 8
    skills = {s["name"]: s["total"] for s in block["skills"]}
    assert skills["Spot"] == 8 + 1  # the master's ranks and the cat's Wisdom beat its own +3
    assert skills["Hide"] == 14
    assert skills["Knowledge (arcana)"] == 8 - 1  # Int 8
    assert "Craft (pottery)" not in skills  # 1 rank and Int 8: below +1
    assert block["familiar_abilities"][-1] == "speak-with-master"
    assert block["spell_resistance"] is None and block["augmented"]
    high = familiar_block(dict(BY_SLUG["imp"], description=""), dict(master, level=13))
    assert high["spell_resistance"] == 18 and not high["augmented"]
    assert "scry-on-familiar" in high["familiar_abilities"]


def test_improved_familiar_is_a_feat_wizards_and_sorcerers_can_take():
    assert "improved-familiar" not in NEVER_CHOSEN
    feats = {f["slug"]: f for f in json.loads((DATA_DIR / "feats.json").read_text(encoding="utf-8"))}
    needs = feats["improved-familiar"]["prerequisites"]
    wizard = Character("wizard", 5, {}, 2, {}, 5, {"familiar"})
    assert meets(wizard, needs)
    assert not meets(Character("wizard", 4, {}, 2, {}, 4, {"familiar"}), needs)
    assert not meets(Character("cleric", 5, {}, 3, {}, 5, set()), needs)


# --- in a generated settlement ---------------------------------------------------------

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Owlbury", 1500, 31)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_familiars_go_to_arcane_casters_and_adepts(town):
    people = Person.objects.filter(settlement=town).select_related("character_class")
    with_familiar = [p for p in people if p.familiar]
    assert with_familiar
    for person in with_familiar:
        assert can_have_familiar(person.character_class.slug, person.level)
        assert person.familiar in BY_SLUG
        has_feat = any(f["slug"] == "improved-familiar" for f in person.feats)
        assert BY_SLUG[person.familiar]["improved"] == has_feat


def test_the_person_page_shows_the_familiar_with_roll_buttons(owner_client, town):
    person = Person.objects.filter(settlement=town).exclude(familiar="").first()
    html = owner_client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert 'id="familiar"' in html
    assert BY_SLUG[person.familiar]["name"] in html
    assert "Empathic link (Su)" in html
    # The master's d20s, then the familiar's: initiative, grapple, three saves, abilities, skills.
    assert html.count('class="d20-button"') >= 20 + 5
    # Damage rolls.
    assert 'data-dice="' in html


def test_the_master_gains_the_familiar_s_benefit(town):
    from world.sheet import character_sheet

    person = Person.objects.filter(settlement=town).exclude(familiar="").first()
    with_it = character_sheet(person)
    effects = BY_SLUG[person.familiar]["master_effects"]
    person.familiar = ""
    without = character_sheet(person)
    assert "familiar" in with_it and "familiar" not in without
    for effect in effects:
        if effect.get("condition"):
            continue
        if effect["target"] == "hp":
            assert with_it["hp"] == without["hp"] + effect["bonus"]
        elif effect["target"].startswith("save."):
            key = effect["target"][5:]
            total = {s["key"]: s["total"] for s in with_it["saves"]}[key]
            assert total == {s["key"]: s["total"] for s in without["saves"]}[key] + effect["bonus"]


def test_the_familiar_list_page(member_client, srd_loaded):
    html = member_client.get(reverse("rules:familiar_list")).content.decode()
    assert "Pseudodragon" in html and "Master gains a +3 bonus on Move Silently checks." in html

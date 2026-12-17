"""Spells worked out for a caster (engine/spell_rolls.py, rules/spell_text.py,
world/spell_caster.py, world/spell_views.py)."""
import pytest
from django.urls import reverse

from engine.effects import validate_effect
from engine.spell_rolls import (
    counted, evaluate, fixed_dice, in_words, parse, per_level_at, range_at, validate_rolls, work_out,
)
from rules.models import Domain, Feat, Spell
from world.models import Person
from world.sheet import casting_entries, prepare
from world.spell_caster import caster_of, castable_spells


# --- The engine ----------------------------------------------------------------------

def test_formulas_follow_the_caster_level():
    assert evaluate("min(CL,10)d6", 6) == "6d6" and evaluate("min(CL,10)d6", 14) == "10d6"
    assert evaluate("2d4+min(CL,10)", 6) == "2d4+6"
    assert evaluate("max(1,CL//2)d8", 1) == "1d8" and evaluate("max(1,CL//2)d8", 9) == "4d8"
    assert evaluate("d20+min(CL,10)", 12) == "1d20+10"
    assert evaluate("min(1+(CL-1)//2,5)", 6) == "3"
    assert in_words("min(CL,10)d6") == "1d6 per caster level (max 10d6)"
    assert in_words("2d4+min(CL,10)") == "2d4 + caster level (max 10)"


@pytest.mark.parametrize("bad", ["", "__import__('os')", "CL**2", "1d6+2d8", "min(CL)d6", "open(1)", "x" * 90,
                                 "CL.real", "1d1"])
def test_formulas_allow_only_plain_arithmetic(bad):
    with pytest.raises(ValueError):
        parse(bad)


def test_range_duration_and_targets_by_level():
    assert range_at("Close (25 ft. + 5 ft./2 levels)", 7) == "Close (40 ft.)"
    assert range_at("Long (400 ft. + 40 ft./level)", 6) == "Long (640 ft.)"
    assert per_level_at("1 round/level (D)", 6) == "6 rounds (D)"
    assert per_level_at("10 min./level", 3) == "30 min."
    assert per_level_at("One creature/level, no two of which", 4) == "4 creatures, no two of which"
    assert per_level_at("1 day/level", 2) == "2 days"


def test_plain_dice_get_buttons_but_not_those_that_grow():
    found = [dice for _s, _e, dice in fixed_dice(
        "dazed for 1d3 rounds, 1d6+4 points, 1d6 points of fire damage per caster level (maximum 10d6), "
        "1d20 + caster level")]
    assert found == ["1d3", "1d6+4"]


def test_bonuses_count_only_for_their_spells():
    illusion = {"school": "Illusion", "saving_throw": "Will negates", "spell_resistance": "Yes"}
    fire = {"school": "Evocation", "descriptors": ["Fire"], "saving_throw": "None", "spell_resistance": "Yes"}
    effects = [{"target": "spell_dc", "bonus": 1, "type": "racial", "spells": {"school": "Illusion"}},
               {"target": "caster_level", "bonus": 1, "type": "untyped", "spells": {"descriptor": "fire"}},
               {"target": "caster_level_check", "bonus": 2, "type": "untyped"}]
    caster = {"caster_level": 5, "spell_level": 2, "ability_mod": 3, "effects": effects}
    worked = work_out(illusion, caster)
    assert (worked["caster_level"], worked["dc"], worked["sr_check"]) == (5, 16, 7)
    worked = work_out(fire, caster)
    assert (worked["caster_level"], worked["dc"], worked["sr_check"]) == (6, None, 8)
    assert [e["target"] for e in counted(effects, fire)] == ["caster_level", "caster_level_check"]


def test_spell_effects_are_checked():
    validate_effect({"target": "spell_dc", "bonus": 1, "type": "untyped", "spells": "choice"})
    for bad in ({"target": "save.will", "bonus": 1, "type": "untyped", "spells": "choice"},
                {"target": "spell_dc", "bonus": 1, "type": "untyped", "spells": {"colour": "red"}}):
        with pytest.raises(ValueError):
            validate_effect(bad)


# --- The rules data --------------------------------------------------------------------

@pytest.mark.django_db
def test_every_spell_roll_is_valid_and_its_words_are_in_the_text(srd_loaded):
    with_rolls = Spell.objects.exclude(rolls=[])
    assert with_rolls.count() >= 75
    for spell in with_rolls:
        validate_rolls(spell.rolls)
        for roll in spell.rolls:
            assert not roll.get("after") or roll["after"] in spell.description, (spell.slug, roll["after"])
    assert Spell.objects.get(slug="hypnotic-pattern").rolls[0]["dice"] == "2d4+min(CL,10)"


@pytest.mark.django_db
def test_feats_domains_and_gnomes_carry_spell_effects(srd_loaded):
    assert Feat.objects.get(slug="spell-focus").effects[0]["spells"] == "choice"
    assert Domain.objects.get(slug="good").effects[0]["spells"] == {"descriptor": "Good"}
    from rules.models import RacialTrait
    assert RacialTrait.objects.get(slug="gnome-illusion-focus").effects[0]["target"] == "spell_dc"


@pytest.mark.django_db
def test_the_rules_page_works_out_a_level_typed_in(client, django_user_model, srd_loaded):
    client.force_login(django_user_model.objects.create_user(username="reader", password="a-long-test-password-1"))
    url = reverse("rules:spell_detail", args=["fireball"])
    plain = client.get(url).content.decode()
    assert "Long (400 ft. + 40 ft./level)" in plain and "1d6 per caster level (max 10d6)" in plain
    assert 'name="level"' in plain
    worked = client.get(url + "?level=6").content.decode()
    assert "Long (640 ft.)" in worked and "<strong>6d6</strong>" in worked and 'data-dice="6d6"' in worked
    assert client.get(url + "?level=abc").status_code == 200


# --- For a person ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Spellford", 1500, 44, parameters={})


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def caster(town, cls):
    """Someone of the class who casts spells already."""
    for person in Person.objects.filter(settlement=town, character_class__slug=cls).select_related(
            "race", "character_class").order_by("-level", "index"):
        person.settlement = town
        prepare(person)
        if casting_entries(person.spellcasting) and casting_entries(person.spellcasting)[0].get("caster_level"):
            return person
    pytest.skip(f"no {cls} who casts spells in the test town")


@pytest.mark.django_db
def test_a_caster_sees_their_own_numbers(owner_client, town):
    person = caster(town, "cleric")
    entry = casting_entries(person.spellcasting)[0]
    spell = Spell.objects.get(slug="cure-light-wounds")
    found = caster_of(person, spell, "cleric")
    assert found["caster_level"] == entry["caster_level"] and found["spell_level"] == 1
    response = owner_client.get(reverse("world:person_spell", args=[town.pk, person.number, spell.slug])
                                + "?list=cleric")
    content = response.content.decode()
    level = entry["caster_level"]
    assert response.status_code == 200 and f"caster level {level}" in content
    assert f'data-dice="1d8+{min(level, 5)}"' in content
    assert f"DC {10 + 1 + (person.wis_score - 10) // 2}" in content


@pytest.mark.django_db
def test_feats_and_domains_change_the_numbers(town):
    person = caster(town, "cleric")
    entry = casting_entries(person.spellcasting)[0]
    entry["domains"] = ["good"]
    person.feats = list(person.feats or []) + [{"slug": "spell-focus", "choice": "evocation"}]
    smite = Spell.objects.get(slug="holy-smite")
    found = caster_of(person, smite, "cleric")
    from engine.spell_rolls import work_out as worked_out
    from rules.views import spell_facts
    worked = worked_out(spell_facts(smite), found)
    assert worked["caster_level"] == entry["caster_level"] + 1
    assert worked["dc"] == 10 + 4 + (person.wis_score - 10) // 2 + 1


@pytest.mark.django_db
def test_the_spell_list_shows_what_they_can_cast(owner_client, town):
    sorcerer = caster(town, "bard")
    entry = casting_entries(sorcerer.spellcasting)[0]
    known = {slug for slugs in entry["known"].values() for slug in slugs}
    listed = {spell.slug for _level, spells in castable_spells(sorcerer, entry) for spell in spells}
    assert listed and listed <= known
    content = owner_client.get(reverse("world:person_spells", args=[town.pk, sorcerer.number])).content.decode()
    assert reverse("world:person_spell", args=[town.pk, sorcerer.number, sorted(listed)[0]]) in content
    page = owner_client.get(reverse("world:person_detail", args=[town.pk, sorcerer.number])).content.decode()
    assert reverse("world:person_spells", args=[town.pk, sorcerer.number]) in page


@pytest.mark.django_db
def test_people_without_spells_and_other_users_get_nothing(owner_client, member_client, town):
    fighter = Person.objects.filter(settlement=town, character_class__slug__in=["fighter", "warrior", "commoner"]).first()
    assert owner_client.get(reverse("world:person_spells", args=[town.pk, fighter.number])).status_code == 404
    wizard = caster(town, "wizard")
    assert member_client.get(reverse("world:person_spells", args=[town.pk, wizard.number])).status_code == 404

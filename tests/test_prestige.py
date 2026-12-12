"""Prestige classes: the SRD data, requirements (engine/prestige.py), the
spellcasting they advance and the sheet's warnings."""
import pytest

from engine.multiclass import class_totals, spellcasting_levels
from engine.parameters import with_defaults
from engine.prestige import unmet, validate_requirements
from rules.models import CharacterClass, ClassType, Spell
from rules.weighting import class_weights
from world.details import DetailContext, ensure_details
from world.models import Person
from world.previews import highest_levels
from world.sheet import recompute, sheet_warnings

pytestmark = pytest.mark.django_db

SRD_PRESTIGE = {
    "arcane-archer", "arcane-trickster", "archmage", "assassin", "blackguard", "dragon-disciple",
    "duelist", "dwarven-defender", "eldritch-knight", "hierophant", "horizon-walker",
    "loremaster", "mystic-theurge", "shadowdancer", "thaumaturgist",
}


# The data.

def test_the_fifteen_srd_prestige_classes_are_loaded_and_valid():
    prestige = CharacterClass.objects.filter(class_type=ClassType.PRESTIGE)
    assert {cls.slug for cls in prestige} == SRD_PRESTIGE
    for cls in prestige:
        cls.full_clean()
        assert cls.requirements, cls.slug
        assert len(cls.progression) in (5, 10), cls.slug


def test_tables_match_the_srd():
    archer = CharacterClass.objects.get(slug="arcane-archer")
    assert (archer.hit_die, archer.bab_progression, archer.fort_progression,
            archer.ref_progression, archer.will_progression) == (8, "full", "good", "good", "poor")
    knight = CharacterClass.objects.get(slug="eldritch-knight")
    assert "casting" not in knight.progression[0]  # the first level adds no spells
    assert knight.progression[1]["casting"] == ["arcane"]
    theurge = CharacterClass.objects.get(slug="mystic-theurge")
    assert theurge.progression[0]["casting"] == ["arcane", "divine"]
    assert CharacterClass.objects.get(slug="eldritch-knight").feat_grants == {
        "bonus": [{"levels": [1], "from": "fighter"}]}


def test_assassins_and_blackguards_have_their_own_spell_lists():
    assert Spell.objects.get(slug="true-strike").class_levels["assassin"] == 1
    assert Spell.objects.get(slug="poison").class_levels == {**Spell.objects.get(
        slug="poison").class_levels, "assassin": 4, "blackguard": 4}
    assert Spell.objects.filter(class_levels__has_key="blackguard").count() >= 15
    assassin = CharacterClass.objects.get(slug="assassin")
    assert assassin.spellcasting["list"] == "assassin"
    assert assassin.progression[0]["spells_known"][0] == 2


def test_prestige_classes_are_never_a_starting_class():
    assert not SRD_PRESTIGE & set(class_weights(with_defaults({}), set()))


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Highcourt", 600, 33, parameters={"magic": 100})


def test_prestige_classes_have_no_highest_level_of_their_own(town):
    assert not SRD_PRESTIGE & set(highest_levels(town))


# Requirements.

def test_requirements_are_checked_one_by_one():
    needs = [{"base_attack": 6}, {"skill": "Hide", "ranks": 8}, {"feat": "dodge"},
             {"feat": "weapon-focus", "choice": ["longbow", "shortbow"]}, {"race": ["elf"]},
             {"feat_type": ["Metamagic"], "count": 1}, {"language": "Draconic"}]
    character = {
        "race": "elf", "alignment": "CG", "bab": 6, "skills": {"Hide": 8},
        "feats": [{"slug": "dodge"}, {"slug": "weapon-focus", "choice": "longbow"},
                  {"slug": "empower-spell"}],
        "feat_types": {"empower-spell": ["Metamagic"]}, "languages": ["Common", "Draconic"],
    }
    assert unmet(character, needs) == []
    character["bab"] = 5
    character["feats"][1]["choice"] = "longsword"
    assert unmet(character, needs) == [{"base_attack": 6},
                                       {"feat": "weapon-focus", "choice": ["longbow", "shortbow"]}]
    assert unmet(character, [], ["LE", "NE", "CE"]) == [{"alignment": ["LE", "NE", "CE"]}]


def test_subject_skills_and_spells():
    character = {
        "skills": {"Knowledge (arcana)": 10, "Knowledge (history)": 10, "Perform (dance)": 5},
        "casting": [{"kind": "arcane", "style": "spellbook", "highest": 3,
                     "spells": {"mage-hand": (0, "Transmutation"), "fireball": (3, "Evocation"),
                                "teleport": (5, "Conjuration")}}],
    }
    assert meets_all(character, [{"skill": "Knowledge", "ranks": 10, "count": 2},
                                 {"skill": "Perform", "ranks": 3}, {"spell": "mage-hand"},
                                 {"casts": "arcane", "spell_level": 3}])
    assert not meets_all(character, [{"spell": "teleport"}])  # not castable yet
    assert not meets_all(character, [{"casts": "divine", "spell_level": 1}])
    assert not meets_all(character, [{"casts": "arcane", "spell_level": 0, "style": "spontaneous"}])


def meets_all(character, needs):
    return not unmet(character, needs)


def test_bad_requirements_are_refused():
    validate_requirements([{"base_attack": 6}])
    for bad in ({"base_attack": 6}, [{"weird": 1}], ["dodge"]):
        with pytest.raises(ValueError):
            validate_requirements(bad)


# Spellcasting advanced by prestige levels.

CONFIGS = {"wizard": {"kind": "arcane"}, "cleric": {"kind": "divine"}, "sorcerer": {"kind": "arcane"}}


def rows(levels, **row):
    return [dict(row) for _ in range(levels)]


def test_prestige_levels_advance_the_right_class():
    knight = [{}] + rows(9, casting=["arcane"])  # from its 2nd level on
    path = [{"class": "cleric", "levels": 2}, {"class": "wizard", "levels": 5},
            {"class": "eldritch-knight", "levels": 3}]
    levels = spellcasting_levels(class_totals(path), CONFIGS, {"eldritch-knight": knight})
    assert levels == [("wizard", 7, 0), ("cleric", 2, 0)]

    theurge = rows(10, casting=["arcane", "divine"])
    path = [{"class": "cleric", "levels": 3}, {"class": "wizard", "levels": 3},
            {"class": "mystic-theurge", "levels": 4}]
    levels = spellcasting_levels(class_totals(path), CONFIGS, {"mystic-theurge": theurge})
    assert levels == [("cleric", 7, 0), ("wizard", 7, 0)]

    hierophant = rows(5, caster_level=["divine"])
    path = [{"class": "cleric", "levels": 13}, {"class": "hierophant", "levels": 2}]
    levels = spellcasting_levels(class_totals(path), CONFIGS, {"hierophant": hierophant})
    assert levels == [("cleric", 13, 2)]


def make(town, path, **fields):
    person = Person.objects.filter(settlement=town, character_class__isnull=False).first()
    classes = {cls.slug: cls for cls in CharacterClass.objects.all()}
    person.character_class = classes[path[0]["class"]]
    person.level = sum(step["levels"] for step in path)
    person.class_levels = path
    person.detailed = False
    person.skills, person.feats, person.spellcasting = {}, [], {}
    for name, value in fields.items():
        setattr(person, name, value)
    person.save()
    return Person.objects.get(pk=person.pk)


def test_an_eldritch_knight_casts_as_a_higher_wizard(town):
    path = [{"class": "fighter", "levels": 1}, {"class": "wizard", "levels": 5},
            {"class": "eldritch-knight", "levels": 3}]
    person = make(town, path, int_score=16)
    recompute(person)
    assert person.spellcasting["list"] == "wizard"
    assert person.spellcasting["caster_level"] == 7


def test_an_assassin_learns_assassin_spells(town):
    path = [{"class": "rogue", "levels": 6}, {"class": "assassin", "levels": 3}]
    person = make(town, path, int_score=15, alignment="NE")
    ensure_details(person, DetailContext(town))
    person.refresh_from_db()
    recompute(person)
    magic = person.spellcasting
    assert magic["list"] == "assassin" and magic["style"] == "spontaneous"
    known = magic["known"]
    assert known["1"] and all(Spell.objects.get(slug=slug).class_levels["assassin"] == 1
                              for slug in known["1"])


def test_the_sheet_warns_about_unmet_requirements(town):
    path = [{"class": "rogue", "levels": 4}, {"class": "assassin", "levels": 1}]
    person = make(town, path, alignment="LG")
    warnings = [w for w in sheet_warnings(person) if w.startswith("Assassin")]
    assert len(warnings) == 1
    assert "alignment" in warnings[0] and "Hide 8 ranks" in warnings[0]

    person.alignment = "NE"
    person.skills = {"Disguise": 4, "Hide": 8, "Move Silently": 8}
    assert not [w for w in sheet_warnings(person) if w.startswith("Assassin")]


def test_rules_pages_show_prestige_classes(town, client):
    from django.urls import reverse

    client.force_login(town.owner)
    for slug in SRD_PRESTIGE:
        page = client.get(reverse("rules:class_detail", args=[slug]))
        assert page.status_code == 200, slug
    assassin = client.get(reverse("rules:class_detail", args=["assassin"])).content.decode()
    assert "Hide 8 ranks" in assassin  # the SRD requirements text
    for slug in ("assassin", "blackguard"):
        spells = client.get(reverse("rules:class_spells", args=[slug])).content.decode()
        assert "Poison" in spells, slug
    listing = client.get(reverse("rules:class_list")).content.decode()
    assert "Prestige class" in listing and "Eldritch Knight" in listing

"""Multiclass characters: the class path maths (engine/multiclass.py) and the
sheet, skills, feats and spells of a person with more than one class."""
import pytest

from engine.combat import roll_hit_points
from engine.familiars import familiar_master
from engine.feats import Character, meets
from engine.multiclass import (
    casting_classes,
    class_level_at,
    class_totals,
    combined_grants,
    hit_dice,
    level_classes,
    multiclass_bab,
    multiclass_saves,
    skill_points_per_level,
    total_level,
    union_class_skills,
)
from engine.progression import base_attack_bonus, base_save
from rules.models import CharacterClass
from world.details import DetailContext, ensure_details
from world.models import Person, stored_spellcasting
from world.sheet import character_sheet, recompute, sheet_warnings, skill_budget

FIGHTER_ROGUE = [{"class": "fighter", "levels": 3}, {"class": "rogue", "levels": 2}]


# The path maths, without the database.

def test_levels_and_class_levels_follow_the_path():
    path = [{"class": "fighter", "levels": 2}, {"class": "rogue", "levels": 1},
            {"class": "fighter", "levels": 1}]
    assert total_level(path) == 4
    assert level_classes(path) == ["fighter", "fighter", "rogue", "fighter"]
    assert class_totals(path) == {"fighter": 3, "rogue": 1}
    assert class_totals(path, 2) == {"fighter": 2}
    assert class_level_at(path)[3] == ("fighter", 3)  # the fighter counts on


def test_attack_bonus_and_saves_add_up_per_class():
    totals = class_totals(FIGHTER_ROGUE)
    assert multiclass_bab(totals, {"fighter": "full", "rogue": "medium"}) == 3 + 1
    saves = multiclass_saves(totals, {"fighter": ("good", "poor", "poor"),
                                      "rogue": ("poor", "good", "poor")})
    assert saves == (3 + 0, 1 + 3, 1 + 0)


def test_a_single_class_gives_the_single_class_numbers():
    for level in (1, 7, 20):
        path = [{"class": "cleric", "levels": level}]
        totals = class_totals(path)
        assert multiclass_bab(totals, {"cleric": "medium"}) == base_attack_bonus(level, "medium")
        assert multiclass_saves(totals, {"cleric": ("good", "poor", "good")}) == (
            base_save(level, "good"), base_save(level, "poor"), base_save(level, "good"))
        assert roll_hit_points(5, 3, hit_dice(path, {"cleric": 8}), level, 1) == \
            roll_hit_points(5, 3, 8, level, 1)


def test_each_level_brings_its_own_hit_die_and_skill_points():
    assert hit_dice(FIGHTER_ROGUE, {"fighter": 10, "rogue": 6}) == [10, 10, 10, 6, 6]
    # Fighter 2 and rogue 8 points a level, Int 0; four times at 1st level.
    assert skill_points_per_level(FIGHTER_ROGUE, {"fighter": 2, "rogue": 8}, 0) == [8, 2, 2, 8, 8]
    rogue_first = list(reversed(FIGHTER_ROGUE))
    assert skill_points_per_level(rogue_first, {"fighter": 2, "rogue": 8}, 0)[0] == 32
    # The first level is the full die of the first class.
    assert roll_hit_points(1, 0, [6, 10], 2, 0) >= 7


def test_class_skills_are_those_of_any_class():
    skills = union_class_skills({"fighter": 3, "rogue": 2},
                                {"fighter": ["Climb", "Ride"], "rogue": ["Climb", "Hide"]})
    assert skills == ["Climb", "Ride", "Hide"]


def test_feat_grants_move_to_the_character_levels_they_come_at():
    path = [{"class": "fighter", "levels": 1}, {"class": "wizard", "levels": 1},
            {"class": "fighter", "levels": 1}]
    grants = combined_grants(path, {
        "fighter": {"bonus": [{"levels": [1, 2, 4], "from": "fighter"}]},
        "wizard": {"granted": {"1": ["scribe-scroll"]}, "bonus": [{"levels": [5], "from": "wizard"}]},
    })
    assert grants == {"granted": {"2": ["scribe-scroll"]},
                      "bonus": [{"levels": [1, 3], "from": "fighter"}]}


def test_class_level_prerequisites_look_at_that_class():
    needs = [{"class": "fighter", "level": 4}]
    rogue_first = Character("rogue", 6, {}, 5, {}, 0, set(), {"rogue": 2, "fighter": 4})
    assert meets(rogue_first, needs)
    assert not meets(Character("fighter", 3, {}, 3, {}, 0, set()), needs)
    assert meets(Character("fighter", 4, {}, 4, {}, 0, set()), needs)


def test_familiar_classes_stack():
    assert familiar_master({"fighter": 3, "wizard": 2, "sorcerer": 1}) == ("wizard", 3)
    assert familiar_master({"fighter": 5}) is None


def test_the_class_with_most_levels_casts_first():
    configs = {"cleric": {"list": "cleric"}, "wizard": {"list": "wizard"}, "fighter": None}
    assert casting_classes({"wizard": 2, "fighter": 4, "cleric": 3}, configs) == [
        ("cleric", 3), ("wizard", 2)]
    assert casting_classes({"wizard": 2, "cleric": 2}, configs)[0] == ("wizard", 2)


def test_stored_spellcasting_keeps_every_class_choices():
    magic = {"list": "cleric", "per_day": [1], "domains": ["sun", "war"],
             "more": [{"list": "wizard", "per_day": [2], "spellbook": {"0": ["light"]}}]}
    assert stored_spellcasting(magic) == {
        "list": "cleric", "domains": ["sun", "war"],
        "more": [{"list": "wizard", "spellbook": {"0": ["light"]}}]}
    assert stored_spellcasting({"list": "wizard", "per_day": [2]}) == {}


# A person of a generated town, given two classes.


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Twinpath", 400, 21)


def make_multiclass(town, path):
    """A resident of the town with the given class path (and no details yet)."""
    person = Person.objects.filter(settlement=town, character_class__isnull=False).first()
    classes = {cls.slug: cls for cls in CharacterClass.objects.all()}
    person.character_class = classes[path[0]["class"]]
    person.level = total_level(path)
    person.class_levels = path
    person.detailed = False
    person.skills, person.feats, person.spellcasting = {}, [], {}
    person.save()
    return Person.objects.get(pk=person.pk)


@pytest.mark.django_db
def test_the_sheet_adds_up_the_classes(town):
    person = make_multiclass(town, FIGHTER_ROGUE)
    assert person.is_multiclass and person.class_path == FIGHTER_ROGUE
    sheet = character_sheet(person)
    assert sheet["bab"] == 4
    assert [save["base"] for save in sheet["saves"]] == [3, 4, 1]
    recompute(person)
    # A fighter's features are bonus feats; the rogue levels bring sneak attack.
    assert {feature["class"] for feature in person.class_features} == {"rogue"}
    sneak = [f for f in person.class_features if f["slug"] == "sneak-attack"]
    assert sneak and sneak[0]["level"] == 1


@pytest.mark.django_db
def test_details_follow_every_class(town):
    person = make_multiclass(town, FIGHTER_ROGUE)
    assert ensure_details(person, DetailContext(town))
    person.refresh_from_db()
    budget = skill_budget(person)
    assert budget["spent"] <= budget["available"]
    assert skill_budget(person)["class_skill"].get("Hide", True)  # a rogue class skill
    sources = [feat["source"] for feat in person.feats]
    assert sources.count("fighter bonus") == 2  # fighter levels 1 and 2
    warnings = sheet_warnings(person)
    assert not [w for w in warnings if "feats" in w or "Skills" in w or "add up" in w], warnings


@pytest.mark.django_db
def test_two_casting_classes_each_get_their_spells(town):
    path = [{"class": "cleric", "levels": 3}, {"class": "wizard", "levels": 2}]
    person = make_multiclass(town, path)
    person.wis_score, person.int_score = 15, 15
    person.save()
    ensure_details(person, DetailContext(town))
    person.refresh_from_db()
    recompute(person)
    magic = person.spellcasting
    assert magic["list"] == "cleric" and magic["caster_level"] == 3
    assert [entry["list"] for entry in magic["more"]] == ["wizard"]
    assert magic["more"][0]["caster_level"] == 2
    assert magic["more"][0]["spellbook"]
    assert not [w for w in sheet_warnings(person) if "spell" in w.lower()]


@pytest.mark.django_db
def test_levels_that_do_not_add_up_are_warned_about(town):
    person = make_multiclass(town, FIGHTER_ROGUE)
    person.level = 7
    assert any("add up" in warning for warning in sheet_warnings(person))


# The pages.

@pytest.mark.django_db
def test_pages_show_every_class(town, client):
    from django.urls import reverse

    path = [{"class": "cleric", "levels": 3}, {"class": "wizard", "levels": 2},
            {"class": "mystic-theurge", "levels": 1}]
    person = make_multiclass(town, path)
    person.wis_score = person.int_score = 15
    person.save()
    assert person.class_label == "Cleric 3 / Wizard 2 / Mystic Theurge 1"
    client.force_login(town.owner)
    page = client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert "Mystic Theurge</a> 1" in page and "character level 6" in page
    assert "Spells: Cleric" in page and "Spells: Wizard" in page

    listing = client.get(reverse("world:person_list", args=[town.pk])).content.decode()
    assert "Prestige class" in listing and "More than one class" in listing
    filtered = client.get(reverse("world:person_list", args=[town.pk]) + "?class=mystic-theurge")
    assert list(filtered.context["page"].object_list) == [person]


@pytest.mark.django_db
def test_the_sheet_edits_the_class_levels(town, client):
    from django.urls import reverse

    from tests.test_character_sheet import sheet_data

    person = make_multiclass(town, [{"class": "fighter", "levels": 4}])
    client.force_login(town.owner)
    url = reverse("world:person_edit", args=[town.pk, person.number])
    response = client.post(url, sheet_data(person, class_path="Rogue 2, Fighter 1, Assassin 1"))
    assert response.status_code == 302, response.context["form"].errors
    person.refresh_from_db()
    assert person.class_levels == [{"class": "rogue", "levels": 2}, {"class": "fighter", "levels": 1},
                                   {"class": "assassin", "levels": 1}]
    assert person.character_class.slug == "rogue" and person.level == 4
    edit_page = client.get(url).content.decode()
    assert "Rogue 2, Fighter 1, Assassin 1" in edit_page

    # Back to one class: the class and level fields.
    response = client.post(url, sheet_data(person, class_path="", character_class=person.character_class_id,
                                           level=3))
    person.refresh_from_db()
    assert person.class_levels == [{"class": "rogue", "levels": 3}] and not person.is_multiclass

    for bad in ("Assassin 2, Rogue 4", "Rogue two", "Nobody 3"):
        response = client.post(url, sheet_data(person, class_path=bad))
        assert response.status_code == 200 and response.context["form"].errors.get("class_path"), bad

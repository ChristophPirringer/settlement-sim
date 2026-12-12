"""Class paths in generation: second base classes and prestige classes
planned backwards from their requirements (engine/class_paths.py,
world/class_planning.py)."""
import pytest

from engine.abilities import person_abilities
from engine.class_paths import (
    NO_RETURN,
    check,
    merge,
    multiclass_chance,
    plan_path,
    prestige_chance,
)
from engine.multiclass import class_totals, total_level
from engine.rng import make_rng
from rules.models import CharacterClass, Race
from world.class_planning import Planner, blended_priority, meet_ability_needs
from world.details import DetailContext, person_details
from world.models import Person
from world.sheet import sheet_warnings

pytestmark = pytest.mark.django_db


# The numbers.

def test_chances_grow_with_level_size_and_trade():
    assert prestige_chance(4, "pc", 4, 50) == 0
    assert prestige_chance(6, "pc", 4, 50) < prestige_chance(10, "pc", 4, 50)
    assert prestige_chance(10, "pc", 1, 50) < prestige_chance(10, "pc", 7, 50)
    assert prestige_chance(10, "pc", 4, 10) < prestige_chance(10, "pc", 4, 90)
    assert prestige_chance(10, "npc", 4, 50) < prestige_chance(10, "pc", 4, 50) / 3
    assert multiclass_chance(1, "pc", 4, 50) == 0
    assert multiclass_chance(3, "pc", 4, 50) < multiclass_chance(12, "pc", 4, 50)


def test_merge_joins_neighbouring_steps():
    assert merge([{"class": "fighter", "levels": 2}, {"class": "fighter", "levels": 1},
                  {"class": "rogue", "levels": 0}, {"class": "rogue", "levels": 2}]) == [
        {"class": "fighter", "levels": 3}, {"class": "rogue", "levels": 2}]


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Crossroads", 900, 12, races=("human", "elf", "dwarf"),
                     parameters={"trade_access": 90})


@pytest.fixture
def planner(town):
    return Planner(town, {c.slug: c for c in CharacterClass.objects.filter(is_active=True)})


def test_requirements_decide_the_earliest_entry(planner):
    every = {"LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"}
    args = (planner.classes, "human", every, planner.feats, planner.spell_lists)
    # An eldritch knight needs martial weapons and 3rd-level arcane spells.
    assert check([{"class": "fighter", "levels": 6}], "eldritch-knight", *args) is None
    assert check([{"class": "fighter", "levels": 1}, {"class": "wizard", "levels": 5}],
                 "eldritch-knight", *args) is not None
    # A dwarven defender must be a dwarf, lawful and have BAB +7.
    assert check([{"class": "fighter", "levels": 7}], "dwarven-defender", *args) is None
    needs = check([{"class": "fighter", "levels": 7}], "dwarven-defender", planner.classes, "dwarf",
                  every, planner.feats, planner.spell_lists)
    assert needs["alignments"] == ["LE", "LG", "LN"]
    assert [f["slug"] for f in needs["feats"]] == ["dodge", "endurance", "toughness"]
    assert needs["abilities"] == {"dex": 13}
    # Feats come with the feats they need: Cleave after Power Attack.
    needs = check([{"class": "fighter", "levels": 7}], "blackguard", *args)
    slugs = [f["slug"] for f in needs["feats"]]
    assert slugs.index("power-attack") < slugs.index("cleave")
    assert needs["skills"] == {"Hide": 5, "Knowledge (religion)": 2}


def test_paths_add_up_and_respect_the_srd(planner):
    seen_prestige = seen_second = 0
    for number in range(600):
        start = ("fighter", "rogue", "wizard", "cleric", "paladin", "monk", "expert")[number % 7]
        level = 3 + number % 14
        race = ("human", "elf", "dwarf")[number % 3]
        path, plan = planner.plan(make_rng(5, "test path", number), start, level, race)
        assert total_level(path) == level and path[0]["class"] == start
        assert all(step["levels"] > 0 for step in path)
        for slug in NO_RETURN:  # a paladin or monk who left never comes back
            steps = [position for position, step in enumerate(path) if step["class"] == slug]
            assert len(steps) <= 1, path
        for step in path:
            info = planner.classes[step["class"]]
            if info.type == "prestige":
                assert step["levels"] <= info.max_level
        assert planner.allowed_alignments(path, plan), path
        if plan:
            seen_prestige += 1
            entry, slug, _needs = plan["entries"][0]
            assert class_totals(path)[slug] >= 1
            before = sum(step["levels"] for step in path[:[s["class"] for s in path].index(slug)])
            assert before == entry - 1
        elif len(path) > 1:
            seen_second += 1
    assert seen_prestige > 20 and seen_second > 20


def test_planned_prestige_classes_come_true(town, planner):
    """Steered skills, feats, spells and abilities meet the requirements,
    and the character sheet agrees (no warnings about them)."""
    context = DetailContext(town)
    carrier = Person.objects.filter(settlement=town, character_class__isnull=False).first()
    classes = {c.slug: c for c in CharacterClass.objects.all()}
    planned = met = 0
    for number in range(160):
        start = ("fighter", "rogue", "wizard", "cleric", "sorcerer", "ranger", "bard", "monk")[number % 8]
        level = 9 + number % 6
        race = ("human", "elf", "dwarf", "half-elf")[number % 4]
        planner.weights = {slug: 1 for slug in planner.weights}
        path, plan = plan_path(make_rng(8, "come true", number), start, level, planner.classes, race,
                               {"LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"}, planner.feats,
                               planner.spell_lists, 7, 100, planner.weights, planner.cache)
        if not plan or number % 2 and planned > 30:
            continue
        planned += 1
        needs = {}
        for _entry, _slug, entry_needs in plan["entries"]:
            needs.update(entry_needs["abilities"])
        target = plan["entries"][0][1]
        priority = blended_priority(classes[start].ability_priority, classes[target].ability_priority, needs)
        scores = person_abilities(8, 5000 + number, "npc_array", "pc", priority, {}, "adult", level)
        meet_ability_needs(scores, needs)
        alignment = planner.allowed_alignments(path, plan)[0]
        base = {"index": 5000 + number, "race": race, "sex": "female", "age_group": "adult",
                "class": start, "level": level, "path": path, "scores": scores, "profession": None,
                "guild_skill": None, "deity": None, "alignment": alignment, "wealth": 500,
                "owner": False, "marital": "single", "partner_name": None, "spouse_race": None,
                "plan": plan}
        details = person_details(context, base)
        if planner.missing(path, race, alignment, scores, details):
            continue
        met += 1
        # The stored person shows no requirement warnings either.
        carrier.character_class = classes[start]
        carrier.level, carrier.class_levels, carrier.alignment = level, path, alignment
        carrier.race = Race.objects.get(slug=race)
        for ability, score in scores.items():
            setattr(carrier, f"{ability}_score", score)
        for field in ("skills", "feats", "spellcasting", "languages"):
            setattr(carrier, field, details[field])
        warnings = [w for w in sheet_warnings(carrier) if "needs:" in w]
        assert not warnings, (path, warnings)
    assert planned >= 20
    assert met >= planned * 0.85


def test_generated_people_have_valid_paths(town):
    people = Person.objects.filter(settlement=town, character_class__isnull=False)
    multi = [p for p in people if len(p.class_levels) > 1]
    for person in people:
        assert total_level(person.class_path) == person.level
        assert person.class_path[0]["class"] == person.character_class.slug
    for person in multi:
        for step in person.class_levels:
            allowed = CharacterClass.objects.get(slug=step["class"]).allowed_alignments
            assert not allowed or person.alignment in allowed
        assert not [w for w in sheet_warnings(person) if "add up" in w or "needs:" in w]

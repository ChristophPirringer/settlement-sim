import random

import pytest

from engine.families import (
    AWAY,
    CHILD,
    DECEASED,
    FATHER_LINE,
    MOTHER_LINE,
    YOUNG,
    age_group,
    child_race,
    inherit_family_names,
    parent_race_options,
    plan_families,
    stay_chance,
)
from engine.people import age_ranges

AGES = {
    "human": (15, 35, 53, 70),
    "elf": (110, 175, 263, 350),
    "half-elf": (20, 62, 93, 125),
    "dwarf": (40, 125, 188, 250),
}


def town(size=2000, seed=1, married=0.4, widowed=0.05):
    """Made-up inhabitants: mostly human, couples of the same race and close age."""
    rng = random.Random(seed)
    people = []
    for index in range(size):
        race = rng.choices(["human", "elf", "half-elf", "dwarf"], [80, 8, 5, 7])[0]
        group = rng.choices(["adult", "middle", "old", "venerable"], [60, 28, 10, 2])[0]
        low, high = age_ranges(*AGES[race])[group]
        people.append([index, race, rng.choice(["female", "male"]), rng.randint(low, high),
                       "single", None])
    order = sorted(range(size), key=lambda i: (people[i][1], people[i][3]))
    pairs = list(zip(order[0::2], order[1::2]))
    rng.shuffle(pairs)
    couples = int(size * married / 2)
    for wife, husband in pairs[:couples]:
        people[wife][1] = people[husband][1]
        people[wife][2], people[husband][2] = "female", "male"
        people[wife][4] = people[husband][4] = "married"
        people[wife][5], people[husband][5] = husband, wife
    for first, _ in pairs[couples:couples + int(size * widowed)]:
        people[first][4] = "widowed"
    return [tuple(person) for person in people]


def test_child_races_follow_the_handbook():
    assert child_race("human", "human") == "human"
    assert child_race("human", "elf") == "half-elf"
    assert child_race("half-elf", "elf") == "half-elf"
    assert child_race("half-elf", "half-elf") == "half-elf"
    assert child_race("dwarf", "human") is None
    options = parent_race_options("half-elf", {"human", "elf", "half-elf"})
    assert ("human", "elf") in options and ("half-elf", "half-elf") in options
    assert set(parent_race_options("half-orc", {"human", "half-orc"})) == {
        ("half-orc", "half-orc"), ("half-orc", "human"), ("human", "half-orc")}


def test_age_groups_include_children():
    assert age_group(10, AGES["human"]) == YOUNG
    assert age_group(15, AGES["human"]) == "adult"
    assert age_group(300, AGES["elf"]) == "old"


def test_every_inhabitant_has_two_parents_who_are_old_enough():
    people = town()
    plan = plan_families(3, people, AGES)
    for index, race, *_ in people:
        mother, father = plan.mother[index], plan.father[index]
        assert mother != father
        gap = plan.born[mother] - plan.born[index]
        assert gap >= 15, (index, gap)


def test_parents_are_alive_at_the_birth_and_couples_of_mixed_sex():
    people = town()
    plan = plan_families(4, people, AGES)
    records = {index: (presence, race, sex, age, died) for index, presence, race, sex, age, died
               in plan.records}
    for child, mother in plan.mother.items():
        for parent in (mother, plan.father[child]):
            if parent in records and records[parent][0] == DECEASED:
                assert records[parent][4] <= plan.born[child]
    sexes = {index: sex for index, race, sex, *_ in people}
    sexes.update({index: record[2] for index, record in records.items()})
    for wife, husband in plan.couples:
        assert (sexes[wife], sexes[husband]) == ("female", "male")


def test_light_records_are_children_relatives_elsewhere_or_dead():
    people = town()
    plan = plan_families(5, people, AGES)
    presences = {presence for _, presence, *_ in plan.records}
    assert presences == {CHILD, AWAY, DECEASED}
    first_new = len(people)
    assert [index for index, *_ in plan.records] == list(range(first_new, first_new + len(plan.records)))
    for index, presence, race, sex, age, died in plan.records:
        if presence == CHILD:
            assert age < AGES[race][0]
        if presence == DECEASED:
            assert died is not None


def test_widowed_people_have_a_late_spouse():
    people = town()
    plan = plan_families(6, people, AGES)
    widowed = [index for index, race, sex, age, status, partner in people if status == "widowed"]
    assert set(plan.late_spouse) == set(widowed)
    dead = {index for index, presence, *_ in plan.records if presence == DECEASED}
    assert set(plan.late_spouse.values()) <= dead


def test_isolation_keeps_families_together():
    people = town()

    def linked(isolation):
        plan = plan_families(7, people, AGES, isolation=isolation)
        return sum(1 for index, *_ in people if plan.mother[index] < len(people)
                   or plan.father[index] < len(people))

    assert linked(0) < linked(50) < linked(100)
    assert stay_chance(0) < stay_chance(50) < stay_chance(100)
    with pytest.raises(ValueError):
        stay_chance(101)


def test_fertility_of_the_mothers_race_changes_family_size():
    people = town()

    def young_children(fertility):
        plan = plan_families(8, people, AGES, fertility={"human": fertility})
        return sum(1 for _, presence, *_ in plan.records if presence == CHILD)

    assert young_children(0.3) < young_children(1.0) < young_children(2.0)


def test_families_are_repeatable():
    people = town(500)
    first = plan_families(9, people, AGES)
    second = plan_families(9, people, AGES)
    assert first.records == second.records and first.mother == second.mother


def test_no_inhabitant_is_married_to_a_sibling():
    people = town()
    plan = plan_families(10, people, AGES, isolation=100)
    partner = {index: p for index, race, sex, age, status, p in people if p is not None}
    for index, other in partner.items():
        assert (plan.mother[index], plan.father[index]) != (plan.mother[other], plan.father[other])


def test_family_names_follow_the_line_and_the_spouse_marries_in():
    people = town(800)
    plan = plan_families(11, people, AGES)
    own = {index: f"Name{index}" for index in plan.born}
    lines = {index: FATHER_LINE for index in plan.born}
    charisma = {index: 10 for index in plan.born}
    birth, current = inherit_family_names(11, plan, own, lines, charisma)

    for child, father in plan.father.items():
        if (plan.mother[child], father) in plan.founders:
            continue
        assert birth[child] == birth[father]
    for wife, husband in plan.couples:
        assert current[wife] == current[husband] == birth[husband]
    # Made-up parents carry their inhabitant's own name.
    for (mother, father), founder in plan.founders.items():
        assert birth[founder] == own[founder]


def test_in_a_mixed_couple_the_higher_charisma_decides_the_line():
    people = town(800)
    plan = plan_families(12, people, AGES)
    own = {index: f"Name{index}" for index in plan.born}
    wife, husband = next(couple for couple in plan.couples if couple not in plan.founders)
    lines = {index: FATHER_LINE for index in plan.born}
    lines[wife] = MOTHER_LINE
    charisma = {index: 10 for index in plan.born}

    charisma[wife] = 16
    birth, current = inherit_family_names(12, plan, own, lines, charisma)
    assert current[husband] == current[wife] == birth[wife]

    charisma[wife], charisma[husband] = 8, 16
    birth, current = inherit_family_names(12, plan, own, lines, charisma)
    assert current[husband] == current[wife] == birth[husband]

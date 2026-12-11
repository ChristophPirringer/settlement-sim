import random
from collections import Counter

import pytest

from engine.faiths import DEVOUT_CLASSES, assign_faiths
from engine.skills import (
    allocate_skills,
    is_class_skill,
    skill_points_by_level,
    validate_class_skills,
)

COMMONER = ["Climb", "Craft", "Handle Animal", "Jump", "Listen", "Profession", "Ride", "Spot",
            "Swim", "Use Rope"]
FARMER = ["Profession (farmer)", "Handle Animal", "Survival"]


def people(size=400):
    rng = random.Random(2)
    return [(index, rng.choice(["human", "dwarf"]), rng.choice(["commoner", "expert", "cleric"]),
             rng.randint(15, 80)) for index in range(size)]


def test_faith_counts_match_the_quotas_and_divine_casters_are_devout():
    inhabitants = people()
    quotas = {"pelor": 150, "moradin": 80, "obad-hai": 20}
    faith = assign_faiths(1, inhabitants, quotas, {"moradin": ["dwarf"]}, {})

    assert Counter(d for d in faith.values() if d) == Counter(quotas)
    for index, race, class_slug, born in inhabitants:
        if class_slug in DEVOUT_CLASSES:
            assert faith[index] is not None


def test_race_and_family_pull_towards_a_deity():
    inhabitants = people()
    quotas = {"pelor": 200, "moradin": 200}
    faith = assign_faiths(2, inhabitants, quotas, {"moradin": ["dwarf"]}, {})
    dwarves = [faith[i] for i, race, *_ in inhabitants if race == "dwarf" and faith[i]]
    assert dwarves.count("moradin") > len(dwarves) * 0.6

    # Children (younger) of a parent follow the parent's deity more often than chance.
    relatives = {index: [index - 1] for index in range(1, 400, 2)}
    inhabitants = [(index, "human", "commoner", 100 - index % 2) for index in range(400)]
    faith = assign_faiths(3, inhabitants, {"pelor": 200, "moradin": 200}, {}, relatives)
    same = sum(1 for child, (parent,) in relatives.items() if faith[child] == faith[parent])
    assert same > 0.7 * len(relatives)


def test_skill_points_follow_the_3_5_rules():
    assert skill_points_by_level(2, 0, 1) == [8]
    assert skill_points_by_level(2, -3, 3) == [4, 1, 1]  # at least 1 per level
    assert skill_points_by_level(2, 1, 2, bonus=1) == [16, 4]  # human bonus
    with pytest.raises(ValueError):
        skill_points_by_level(2, 0, 0)


def test_class_skills_cover_bare_subject_skills():
    assert is_class_skill("Profession (farmer)", COMMONER)
    assert is_class_skill("Climb", COMMONER)
    assert not is_class_skill("Bluff", COMMONER)
    assert is_class_skill("Knowledge (religion)", ["Knowledge (religion)"])
    assert not is_class_skill("Knowledge (arcana)", ["Knowledge (religion)"])
    validate_class_skills(["Craft", "Knowledge", "Knowledge (religion)", "Spot"])
    with pytest.raises(ValueError):
        validate_class_skills(["Dancing"])


def test_ranks_respect_the_caps_and_favour_the_profession():
    for seed in range(50):
        ranks = allocate_skills(random.Random(seed), [8], COMMONER, FARMER, {"wis": 1})
        assert sum(r if is_class_skill(s, COMMONER) else 2 * r for s, r in ranks.items()) <= 8
        for skill, value in ranks.items():
            assert value <= (4 if is_class_skill(skill, COMMONER) else 2)
        assert ranks["Profession (farmer)"] == 4  # the main skill is maxed


def test_identical_people_still_differ():
    results = {
        tuple(sorted(allocate_skills(random.Random(seed), [8, 2, 2], COMMONER, FARMER).items()))
        for seed in range(20)
    }
    assert len(results) > 10


def test_experts_pick_their_own_class_skills():
    ranks = allocate_skills(random.Random(1), [24], [], ["Craft (pottery)", "Appraise"],
                            free_class_skills=10)
    assert ranks["Craft (pottery)"] == 4
    # Most points go to class skills (whole ranks).
    whole = sum(value for value in ranks.values() if float(value).is_integer())
    assert whole >= 18

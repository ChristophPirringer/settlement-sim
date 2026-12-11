import math

import pytest

from engine.classes import (
    COMMUNITY_MODIFIERS,
    MAX_LEVEL,
    highest_level,
    parse_dice,
    apply_class_affinity,
    assign_classes,
    career_score,
    class_expectations,
    level_counts,
    level_weights,
    match_levels,
    relative_age,
    validate_class_affinity,
)
from engine.demographics import COMMUNITY_SIZES, LARGEST_COMMUNITY
from engine.rng import make_rng


def test_level_weights_halve_with_a_ratio_of_one_half():
    assert level_weights(0.5, 4) == {1: 1.0, 2: 0.5, 3: 0.25, 4: 0.125}


def test_level_weights_reject_bad_input():
    with pytest.raises(ValueError):
        level_weights(0, 3)
    with pytest.raises(ValueError):
        level_weights(1, 3)
    with pytest.raises(ValueError):
        level_weights(0.5, 0)


def test_there_is_a_modifier_for_every_community_size():
    names = {name for _, name in COMMUNITY_SIZES} | {LARGEST_COMMUNITY}

    assert set(COMMUNITY_MODIFIERS) == names


def test_the_modifiers_are_the_dmg_ones():
    names = [name for _, name in COMMUNITY_SIZES] + [LARGEST_COMMUNITY]

    assert [COMMUNITY_MODIFIERS[name] for name in names] == [-3, -2, -1, 0, 3, 6, 9, 12]


def test_an_unknown_community_size_is_rejected():
    with pytest.raises(ValueError):
        highest_level(1, "fighter", "1d8", "Megacity")


@pytest.mark.parametrize("text, expected", [("1d8", (1, 8)), ("4d4", (4, 4)), ("12d6", (12, 6))])
def test_parse_dice(text, expected):
    assert parse_dice(text) == expected


@pytest.mark.parametrize("text", ["d8", "1d", "0d6", "1d0", "1 d8", "2x4", "", None])
def test_parse_dice_rejects_nonsense(text):
    with pytest.raises(ValueError):
        parse_dice(text)


def test_highest_level_is_the_roll_plus_the_modifier():
    for seed in range(200):
        small_town = highest_level(seed, "fighter", "1d8", "Small town")  # modifier 0
        assert 1 <= small_town <= 8
        assert highest_level(seed, "fighter", "1d8", "Thorp") == small_town - 3
        assert highest_level(seed, "fighter", "1d8", "Small city") == small_town + 6


def test_highest_level_can_rule_a_class_out():
    tops = [highest_level(seed, "paladin", "1d3", "Thorp") for seed in range(50)]

    assert all(top <= 0 for top in tops)  # 1d3 - 3: never a paladin in a thorp


def test_highest_level_never_exceeds_the_maximum():
    tops = [highest_level(seed, "commoner", "4d4", "Metropolis") for seed in range(200)]

    assert max(tops) == MAX_LEVEL  # 4d4 + 12 often goes past 20


def test_highest_level_is_repeatable_and_varies_by_class():
    assert highest_level(5, "rogue", "1d8", "Small town") == highest_level(5, "rogue", "1d8", "Small town")
    rolls = {highest_level(5, slug, "1d8", "Small town") for slug in ("a", "b", "c", "d", "e", "f")}
    assert len(rolls) > 1


def test_affinity_multiplies_the_listed_classes():
    assert apply_class_affinity({"a": 10, "b": 10}, {"a": 2.0}) == {"a": 20.0, "b": 10.0}


def test_no_affinity_leaves_the_weights_alone():
    assert apply_class_affinity({"a": 10, "b": 5}, {}) == {"a": 10, "b": 5}


def test_affinity_never_turns_a_zero_weight_into_something():
    assert apply_class_affinity({"a": 0}, {"a": 3.0}) == {"a": 0}


def test_valid_affinities_pass_validation():
    validate_class_affinity({})
    validate_class_affinity({"fighter": 2.0, "wizard": 1})


@pytest.mark.parametrize("affinity", [
    ["fighter"],            # not a dictionary
    {"fighter": 0},         # not above zero
    {"fighter": -1},        # negative
    {"fighter": "2"},       # text instead of a number
    {"fighter": True},      # a boolean is not a number here
    {"": 2},                # an empty class slug
])
def test_invalid_affinities_are_rejected(affinity):
    with pytest.raises(ValueError):
        validate_class_affinity(affinity)


def test_class_and_trait_streams_are_independent():
    assert make_rng(5, "class", 3).random() != make_rng(5, "person", 3).random()


def test_expectations_follow_the_weights_without_affinity():
    result = class_expectations({"x": 100}, {"a": 3, "b": 1}, {})

    assert result == pytest.approx({"a": 75, "b": 25})


def test_expectations_follow_the_race_affinity():
    result = class_expectations({"x": 100}, {"a": 1, "b": 1}, {"x": {"a": 3}})

    assert result == pytest.approx({"a": 75, "b": 25})


def test_expectations_add_up_over_several_races():
    # x: 50 people, a is 3 times as likely as b: 37.5 a, 12.5 b.
    # y: 50 people, no preference: 25 a, 25 b.
    result = class_expectations({"x": 50, "y": 50}, {"a": 1, "b": 1}, {"x": {"a": 3}})

    assert result == pytest.approx({"a": 62.5, "b": 37.5})


def test_expectations_add_up_to_the_number_of_people():
    result = class_expectations(
        {"x": 120, "y": 30}, {"a": 9100, "b": 500, "c": 3.7}, {"x": {"b": 2.0}})

    assert sum(result.values()) == pytest.approx(150)


def test_assign_classes_gives_every_class_exactly_its_quota():
    people = [(i, "x" if i % 3 else "y") for i in range(100)]

    classes = assign_classes(1, people, {"a": 60, "b": 40, "c": 0}, {})

    assert sorted(classes) == list(range(100))
    assert list(classes.values()).count("a") == 60
    assert list(classes.values()).count("b") == 40
    assert "c" not in classes.values()


def test_assign_classes_is_repeatable():
    people = [(i, "x") for i in range(50)]

    assert assign_classes(2, people, {"a": 30, "b": 20}, {}) == \
        assign_classes(2, people, {"a": 30, "b": 20}, {})


def test_assign_classes_follows_the_race_affinity():
    people = [(i, "x" if i % 2 == 0 else "y") for i in range(200)]

    classes = assign_classes(3, people, {"a": 100, "b": 100}, {"x": {"a": 20.0}})

    a_among_x = sum(1 for i, race in people if race == "x" and classes[i] == "a")
    a_among_y = sum(1 for i, race in people if race == "y" and classes[i] == "a")
    assert a_among_x > a_among_y + 5


def test_assign_classes_rejects_quotas_that_do_not_fit():
    with pytest.raises(ValueError):
        assign_classes(1, [(i, "x") for i in range(5)], {"a": 3}, {})


def test_relative_age_runs_from_zero_to_one():
    assert relative_age(15, 15, 70) == 0
    assert relative_age(70, 15, 70) == 1
    assert relative_age(500, 15, 70) == 1  # capped
    assert relative_age(5, 15, 70) == 0    # capped
    assert relative_age(40, 15, 70) == pytest.approx(25 / 55)


def test_relative_age_compares_races_fairly():
    # An elf of 175 and a human of 30 are about equally far through adult life.
    assert relative_age(175, 110, 350) == pytest.approx(relative_age(30, 15, 70), abs=0.01)


def test_relative_age_rejects_bad_brackets():
    with pytest.raises(ValueError):
        relative_age(30, 70, 15)


def test_career_score_is_repeatable():
    assert career_score(4, 9, 0.5) == career_score(4, 9, 0.5)


def test_older_people_score_higher_on_average():
    young = sum(career_score(1, index, 0.1) for index in range(1000))
    old = sum(career_score(1, index, 0.9) for index in range(1000))

    assert old > young + 400  # about 0.63 per person


def test_prodigies_occur():
    extras = [career_score(1, index, 0.25) - math.sqrt(0.25) for index in range(4000)]

    share = sum(1 for extra in extras if extra > 0.3) / 4000
    assert 0.02 < share < 0.09  # about 3% prodigies plus a little noise


def test_stalled_careers_occur():
    extras = [career_score(1, index, 0.25) - math.sqrt(0.25) for index in range(4000)]

    share = sum(1 for extra in extras if extra < -0.25) / 4000
    assert 0.09 < share < 0.20  # about 12% stalled plus a little noise


def test_match_levels_gives_the_lowest_levels_to_the_lowest_scores():
    result = match_levels({"p": 0.9, "q": 0.1, "r": 0.5}, {1: 2, 2: 1})

    assert result == {"q": 1, "r": 1, "p": 2}


def test_match_levels_needs_matching_totals():
    with pytest.raises(ValueError):
        match_levels({"p": 1.0}, {1: 2})


def test_level_counts_add_up_and_stay_within_the_cap():
    counts = level_counts(1, "fighter", 0.5, 6, 200)

    assert sum(counts.values()) == 200
    assert set(counts) == set(range(1, 7))
    assert counts[1] == max(counts.values())


def test_level_counts_for_nobody_are_all_zero():
    assert level_counts(1, "fighter", 0.5, 4, 0) == {1: 0, 2: 0, 3: 0, 4: 0}


def test_level_counts_follow_the_ratio():
    counts = level_counts(1, "fighter", 0.5, 6, 1000)

    assert 0.38 < counts[1] / 1000 < 0.63  # about 0.5, varied a little


def test_level_counts_are_repeatable():
    assert level_counts(3, "wizard", 0.5, 8, 300) == level_counts(3, "wizard", 0.5, 8, 300)


def test_the_level_ratio_varies_between_classes():
    results = {
        tuple(level_counts(1, slug, 0.5, 6, 500).items())
        for slug in ["a", "b", "c", "d", "e"]
    }

    assert len(results) > 1
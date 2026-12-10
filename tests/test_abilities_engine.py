import pytest

from engine.abilities import (
    ABILITIES,
    ELITE_ARRAY,
    NPC_ARRAY,
    ability_order,
    age_modifiers,
    base_scores,
    modifier,
    person_abilities,
    validate_priority,
)
from engine.people import ADULT, MIDDLE, OLD, VENERABLE
from engine.rng import make_rng

PRIORITY = ["str", "con", "dex", "wis", "cha", "int"]


def scores(**changes):
    """The abilities of one fixed person; any argument can be changed."""
    arguments = dict(
        seed=1, index=5, method="npc_array", class_type="npc", priority=PRIORITY,
        racial={}, age_group=ADULT, level=1,
    )
    arguments.update(changes)
    return person_abilities(**arguments)


def test_the_arrays_have_the_dmg_values():
    assert NPC_ARRAY == (13, 12, 11, 10, 9, 8)
    assert ELITE_ARRAY == (15, 14, 13, 12, 10, 8)


@pytest.mark.parametrize("score, expected", [
    (10, 0), (11, 0), (12, 1), (9, -1), (8, -1), (7, -2), (18, 4), (1, -5),
])
def test_modifier(score, expected):
    assert modifier(score) == expected


@pytest.mark.parametrize("group, physical, mental", [
    (ADULT, 0, 0), (MIDDLE, -1, 1), (OLD, -3, 2), (VENERABLE, -6, 3),
])
def test_age_modifiers(group, physical, mental):
    result = age_modifiers(group)

    assert [result[a] for a in ("str", "dex", "con")] == [physical] * 3
    assert [result[a] for a in ("int", "wis", "cha")] == [mental] * 3


def test_an_unknown_age_group_is_rejected():
    with pytest.raises(ValueError):
        age_modifiers("ancient")


def test_valid_priorities_pass_validation():
    validate_priority(list(ABILITIES))
    validate_priority(PRIORITY)


@pytest.mark.parametrize("priority", [
    ["str", "dex", "con", "int", "wis"],                # only five
    ["str", "str", "con", "int", "wis", "cha"],         # a duplicate
    ["str", "dex", "con", "int", "wis", "luck"],        # an unknown ability
    "str dex con int wis cha",                          # not a list
])
def test_invalid_priorities_are_rejected(priority):
    with pytest.raises(ValueError):
        validate_priority(priority)


def test_base_scores_by_class_type_for_the_array_method():
    assert base_scores("npc_array", make_rng(1, "t"), "npc") == [13, 12, 11, 10, 9, 8]
    assert base_scores("npc_array", make_rng(1, "t"), "pc") == [15, 14, 13, 12, 10, 8]
    assert base_scores("npc_array", make_rng(1, "t"), "prestige") == [15, 14, 13, 12, 10, 8]


@pytest.mark.parametrize("method", ["3d6", "4d6"])
def test_rolled_scores_are_six_sorted_values_in_range(method):
    for index in range(200):
        result = base_scores(method, make_rng(index, "t"), "pc")

        assert len(result) == 6
        assert result == sorted(result, reverse=True)
        assert all(3 <= score <= 18 for score in result)


def test_dropping_the_lowest_die_raises_the_average():
    def mean(method):
        total = sum(sum(base_scores(method, make_rng(i, "t"), "pc")) for i in range(300))
        return total / (300 * 6)

    assert mean("4d6") > mean("3d6") + 1.2  # about 12.2 against 10.5


def test_the_most_important_ability_is_usually_first_and_rarely_last():
    firsts = [ability_order(make_rng(1, "t", i), PRIORITY)[0] for i in range(400)]
    lasts = [ability_order(make_rng(1, "t", i), PRIORITY)[-1] for i in range(400)]

    assert firsts.count("str") / 400 > 0.45
    assert lasts.count("str") / 400 < 0.05


def test_a_persons_abilities_are_repeatable():
    assert scores() == scores()
    assert scores(index=6) != scores(index=5) or scores(index=7) != scores(index=5)


def test_racial_modifiers_are_added():
    plain = scores()
    changes = {"str": 2, "int": -2, "cha": -2}
    modified = scores(racial=changes)

    for ability in ABILITIES:
        assert modified[ability] - plain[ability] == changes.get(ability, 0)


def test_age_modifiers_are_added():
    plain = scores()
    old = scores(age_group=OLD)

    for ability in ("str", "dex", "con"):
        assert old[ability] - plain[ability] == -3
    for ability in ("int", "wis", "cha"):
        assert old[ability] - plain[ability] == 2


def test_scores_never_fall_below_one():
    assert scores(racial={"str": -20})["str"] == 1


@pytest.mark.parametrize("level, increases", [(1, 0), (3, 0), (4, 1), (8, 2), (12, 3)])
def test_a_point_for_every_four_levels(level, increases):
    assert sum(scores(level=level).values()) - sum(scores(level=1).values()) == increases


def test_level_increases_go_to_the_top_two_abilities():
    order = ability_order(make_rng(1, "abilities", 5), PRIORITY)
    base = scores(level=1)

    for level, expected in ((4, {order[0]}), (8, set(order[:2])), (12, set(order[:2]))):
        raised = {a for a in ABILITIES if scores(level=level)[a] > base[a]}

        assert raised == expected


def test_an_unknown_method_is_rejected():
    with pytest.raises(ValueError):
        scores(method="dice")
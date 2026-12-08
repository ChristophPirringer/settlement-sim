import pytest

from engine.people import (
    ADULT,
    AGE_GROUP_SHARES,
    MIDDLE,
    OLD,
    SEXES,
    VENERABLE,
    age_ranges,
    person_traits,
    race_order,
    random_age,
)
from engine.rng import make_rng

HUMAN = (15, 35, 53, 70)


def test_age_ranges_cover_the_four_groups():
    assert age_ranges(*HUMAN) == {
        ADULT: (15, 34),
        MIDDLE: (35, 52),
        OLD: (53, 69),
        VENERABLE: (70, 86),
    }


def test_age_ranges_reject_unordered_brackets():
    with pytest.raises(ValueError):
        age_ranges(15, 53, 35, 70)


def test_the_group_shares_add_up_to_one():
    assert sum(share for _, share in AGE_GROUP_SHARES) == pytest.approx(1.0)


def test_random_age_stays_in_the_range_of_its_group():
    ranges = age_ranges(*HUMAN)
    rng = make_rng(1, "test")

    for _ in range(500):
        group, age = random_age(rng, HUMAN)
        low, high = ranges[group]
        assert low <= age <= high


def test_age_groups_follow_the_shares():
    groups = [person_traits(1, index, HUMAN)[1] for index in range(4000)]

    assert 0.57 < groups.count(ADULT) / 4000 < 0.63
    assert 0.005 < groups.count(VENERABLE) / 4000 < 0.035


def test_a_person_is_repeatable_and_people_differ():
    assert person_traits(7, 3, HUMAN) == person_traits(7, 3, HUMAN)

    assert len({person_traits(7, index, HUMAN) for index in range(50)}) > 10


def test_both_sexes_occur_about_equally_often():
    sexes = [person_traits(3, index, HUMAN)[0] for index in range(2000)]

    assert set(sexes) == set(SEXES)
    assert 0.45 < sexes.count("female") / 2000 < 0.55


def test_race_order_has_one_slot_per_inhabitant():
    slots = race_order(5, {"human": 300, "elf": 40, "dwarf": 0})

    assert len(slots) == 340
    assert slots.count("human") == 300
    assert slots.count("elf") == 40
    assert "dwarf" not in slots


def test_race_order_is_repeatable_and_shuffled():
    first = race_order(5, {"a": 300, "b": 200})

    assert first == race_order(5, {"a": 300, "b": 200})
    assert first != sorted(first)  # the races are mixed, not in blocks


def test_race_order_ignores_the_order_of_the_dict():
    assert race_order(1, {"a": 30, "b": 20}) == race_order(1, {"b": 20, "a": 30})
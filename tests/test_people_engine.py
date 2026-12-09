import pytest

from engine.people import (
    ADULT,
    AGE_GROUP_SHARES,
    MIDDLE,
    OLD,
    SEXES,
    VENERABLE,
    age_group_counts,
    age_group_order,
    age_ranges,
    person_traits,
    race_order,
    shuffled_slots,
)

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


@pytest.mark.parametrize("group", [ADULT, MIDDLE, OLD, VENERABLE])
def test_a_persons_age_lies_in_the_range_of_their_group(group):
    low, high = age_ranges(*HUMAN)[group]

    for index in range(200):
        _, age = person_traits(1, index, HUMAN, group)

        assert low <= age <= high


def test_a_person_is_repeatable_and_people_differ():
    assert person_traits(7, 3, HUMAN, ADULT) == person_traits(7, 3, HUMAN, ADULT)

    assert len({person_traits(7, index, HUMAN, ADULT) for index in range(50)}) > 10


def test_both_sexes_occur_about_equally_often():
    sexes = [person_traits(3, index, HUMAN, ADULT)[0] for index in range(2000)]

    assert set(sexes) == set(SEXES)
    assert 0.45 < sexes.count("female") / 2000 < 0.55


@pytest.mark.parametrize("total", [0, 1, 7, 300, 10_000])
def test_age_group_counts_add_up_exactly(total):
    assert sum(age_group_counts(4, total).values()) == total


def test_age_group_counts_stay_near_the_shares():
    counts = age_group_counts(1, 10_000)

    assert abs(counts[ADULT] / 10_000 - 0.60) < 0.12
    assert counts[VENERABLE] < counts[OLD] < counts[MIDDLE] < counts[ADULT]


def test_age_group_counts_differ_between_seeds():
    results = {tuple(sorted(age_group_counts(seed, 10_000).items())) for seed in range(10)}

    assert len(results) > 5


def test_age_group_counts_are_repeatable():
    assert age_group_counts(5, 1000) == age_group_counts(5, 1000)


def test_age_group_order_has_one_slot_per_person():
    counts = age_group_counts(2, 300)

    slots = age_group_order(2, counts)

    assert len(slots) == 300
    assert all(slots.count(group) == counts[group] for group in counts)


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


def test_different_labels_shuffle_differently():
    counts = {"x": 50, "y": 50}

    assert shuffled_slots(1, "one", counts) != shuffled_slots(1, "two", counts)
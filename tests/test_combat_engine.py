import pytest

from engine.combat import SIZE_MODIFIER, roll_hit_points
from rules.models import Size

@pytest.mark.parametrize("size, expected", [
    ("fine", 8), ("diminutive", 4), ("tiny", 2), ("small", 1), ("medium", 0),
    ("large", -1), ("huge", -2), ("gargantuan", -4), ("colossal", -8),
])
def test_size_modifiers(size, expected):
    assert SIZE_MODIFIER[size] == expected


def test_the_size_table_matches_the_model_choices():
    assert set(SIZE_MODIFIER) == set(Size.values)


def test_the_first_level_is_the_full_hit_die():
    assert roll_hit_points(1, 0, 8, 1, 0) == 8


def test_the_constitution_modifier_is_added():
    assert roll_hit_points(1, 0, 8, 1, 2) == 10
    assert roll_hit_points(1, 0, 8, 1, -1) == 7


def test_a_level_never_gives_less_than_one_hit_point():
    # d4 with -5 Con: every level gives 1, so five levels give 5.
    assert roll_hit_points(1, 0, 4, 5, -5) == 5


def test_hit_points_are_repeatable():
    assert roll_hit_points(3, 7, 10, 8, 1) == roll_hit_points(3, 7, 10, 8, 1)


def test_hit_points_stay_within_the_possible_range():
    for seed in range(200):
        # Level 6, d8: the first level 8, then five rolls of 1 to 8.
        assert 13 <= roll_hit_points(seed, 0, 8, 6, 0) <= 48


def test_the_average_matches_the_dice():
    # Level 11, d6: 6 + ten rolls averaging 3.5 gives 41.
    mean = sum(roll_hit_points(seed, 0, 6, 11, 0) for seed in range(500)) / 500

    assert 40 < mean < 42


def test_people_roll_different_hit_points():
    assert len({roll_hit_points(1, index, 10, 10, 0) for index in range(30)}) > 5

import pytest

from engine.abilities import ABILITIES
from engine.combat import SIZE_MODIFIER, derived_stats, roll_hit_points
from rules.models import Size

SCORES = {ability: 10 for ability in ABILITIES}
GOOD_FORT = ("good", "poor", "poor")


def stats(level=1, bab="full", saves=GOOD_FORT, scores=None, size="medium", effects=()):
    """The derived numbers of one fixed person; any argument can be changed."""
    return derived_stats(level, bab, saves, scores or SCORES, size, list(effects))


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


def test_a_plain_person():
    assert stats() == {
        "bab": 1, "melee": 1, "ranged": 1, "fort": 2, "ref": 0, "will": 0,
        "ac": 10, "initiative": 0,
    }


def test_ability_modifiers_feed_the_numbers():
    scores = dict(SCORES, str=16, dex=14, con=12, wis=8)  # +3, +2, +1, -1

    result = stats(scores=scores)

    assert result["melee"] == 4      # BAB 1 + Str 3
    assert result["ranged"] == 3     # BAB 1 + Dex 2
    assert result["fort"] == 3       # good save 2 + Con 1
    assert result["ref"] == 2        # poor save 0 + Dex 2
    assert result["will"] == -1      # poor save 0 + Wis -1
    assert result["ac"] == 12
    assert result["initiative"] == 2


def test_size_changes_ac_and_attack():
    small = stats(size="small")
    large = stats(size="large")

    assert (small["ac"], small["melee"], small["ranged"]) == (11, 2, 2)
    assert (large["ac"], large["melee"], large["ranged"]) == (9, 0, 0)


def test_only_effects_without_a_condition_count():
    effects = [
        {"target": "save.all", "bonus": 1, "type": "racial"},
        {"target": "save.all", "bonus": 2, "type": "morale", "condition": "fear"},
    ]

    result = stats(effects=effects)

    assert (result["fort"], result["ref"], result["will"]) == (3, 1, 1)


def test_effects_follow_the_stacking_rule():
    natural = [
        {"target": "ac", "bonus": 3, "type": "natural_armor"},
        {"target": "ac", "bonus": 2, "type": "natural_armor"},
    ]
    dodge = [
        {"target": "ac", "bonus": 1, "type": "dodge"},
        {"target": "ac", "bonus": 1, "type": "dodge"},
    ]

    assert stats(effects=natural)["ac"] == 13  # the same type: only the highest
    assert stats(effects=dodge)["ac"] == 12    # dodge bonuses stack


def test_initiative_effects_are_counted():
    effects = [{"target": "initiative", "bonus": 4, "type": "untyped"}]

    assert stats(effects=effects)["initiative"] == 4


@pytest.mark.parametrize("progression, expected", [("full", 8), ("medium", 6), ("poor", 4)])
def test_the_base_attack_bonus_follows_the_class(progression, expected):
    assert stats(level=8, bab=progression)["bab"] == expected


def test_saves_follow_the_class_progressions():
    result = stats(level=8)

    assert result["fort"] == 6  # good: 2 + 8 // 2
    assert result["ref"] == 2   # poor: 8 // 3
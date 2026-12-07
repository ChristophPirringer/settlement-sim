import pytest

from engine.apportion import apportion_at_least_one
from engine.presence import distribute, presence_probability


def test_common_candidates_are_always_present():
    for population in (10, 1000, 2_000_000):
        assert presence_probability(0.05, population) == 1.0
        assert presence_probability(0.5, population) == 1.0


def test_the_five_percent_boundary_survives_floating_point_noise():
    assert presence_probability(0.04999999999999999, 100) == 1.0


def test_rare_candidates_need_enough_expected_members():
    # 2% of 200 people is 4 expected members: 4 / 20 = 20% chance.
    assert presence_probability(0.02, 200) == pytest.approx(0.2)
    # 2% of 2000 is 40 expected members: certain.
    assert presence_probability(0.02, 2000) == 1.0


def test_zero_share_is_never_present():
    assert presence_probability(0, 1_000_000) == 0.0


def test_counts_add_up_and_common_candidates_exist():
    counts = distribute(42, "races", 100, {"big": 90, "mid": 8, "rare": 2})

    assert sum(counts.values()) == 100
    assert counts["big"] > 0
    assert counts["mid"] > 0  # 8% is over the 5% line, so always present


def test_the_same_seed_gives_the_same_result():
    weights = {"big": 90, "mid": 8, "rare": 1, "tiny": 1}

    assert distribute(7, "races", 200, weights) == distribute(7, "races", 200, weights)


def test_rare_candidates_exist_with_the_expected_probability():
    # "rare" has a 2% share of 200 people: 4 expected members, 20% chance.
    weights = {"big": 98, "rare": 2}

    hits = sum(
        1 for seed in range(2000)
        if distribute(seed, "races", 200, weights)["rare"] > 0
    )

    assert 0.16 < hits / 2000 < 0.24


def test_a_candidate_present_in_a_small_settlement_is_present_in_a_bigger_one():
    """Each candidate's roll depends only on the seed and its name, so a
    higher chance can only ever add candidates, never remove them."""
    weights = {"big": 90, "a": 4, "b": 3, "c": 2, "d": 1}

    for seed in range(300):
        small = {k for k, c in distribute(seed, "x", 100, weights).items() if c}
        large = {k for k, c in distribute(seed, "x", 1000, weights).items() if c}
        assert small <= large


def test_always_present_candidates_are_never_dropped():
    weights = {"main": 96, "keep": 2, "other": 2}

    for seed in range(200):
        counts = distribute(seed, "x", 200, weights, always=("keep",))
        assert counts["keep"] >= 1


def test_something_always_exists():
    # Twenty-five candidates at 4% each: every one is rare, and each has
    # only a 2% chance of existing in a settlement of 10.
    weights = {f"c{i:02d}": 1 for i in range(25)}

    for seed in range(200):
        counts = distribute(seed, "deities", 10, weights)
        assert sum(counts.values()) == 10
        assert sum(1 for c in counts.values() if c) >= 1


def test_never_more_candidates_than_units():
    # Twelve candidates at 8.3% each are all certain, but only 5 people exist.
    weights = {chr(ord("a") + i): 1 for i in range(12)}

    counts = distribute(1, "x", 5, weights)

    assert sum(counts.values()) == 5
    assert {k for k, c in counts.items() if c} == {"a", "b", "c", "d", "e"}
    assert all(c == 1 for c in counts.values() if c)


def test_zero_total_gives_all_zero():
    assert distribute(1, "x", 0, {"a": 1, "b": 2}) == {"a": 0, "b": 0}


def test_no_positive_weight_is_an_error():
    with pytest.raises(ValueError):
        distribute(1, "x", 5, {"a": 0})


def test_zero_weight_candidates_stay_absent():
    assert distribute(1, "x", 100, {"a": 1, "b": 0}) == {"a": 100, "b": 0}


def test_apportion_at_least_one_gives_everyone_one():
    counts = apportion_at_least_one(10, {"a": 9, "b": 1, "c": 0})

    # One each first (8 left), then 8 split 9 : 1 gives 7 and 1.
    assert counts == {"a": 8, "b": 2, "c": 0}


def test_apportion_at_least_one_needs_enough_units():
    with pytest.raises(ValueError):
        apportion_at_least_one(1, {"a": 1, "b": 1})
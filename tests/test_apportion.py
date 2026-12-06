import pytest

from engine.apportion import apportion


@pytest.mark.parametrize("total", [1, 7, 423, 2_000_000])
def test_counts_always_add_up_to_the_total(total):
    weights = {"commoner": 9100, "warrior": 500, "expert": 300, "adept": 50, "bard": 3.7}

    counts = apportion(total, weights)

    assert sum(counts.values()) == total


def test_exact_split_when_no_rounding_is_needed():
    assert apportion(10, {"a": 9, "b": 1}) == {"a": 9, "b": 1}


def test_leftover_units_go_to_the_largest_remainders():
    # Exact shares are 13.5 and 1.5. Floors give 13 + 1 = 14, one unit is left.
    # The remainders tie, so the key "a" comes first.
    assert apportion(15, {"a": 9, "b": 1}) == {"a": 14, "b": 1}

    # Exact shares 5.5, 2.75, 1.75: floors 5 + 2 + 1 = 8, two units are left.
    # The biggest remainders are 0.75 (b) and 0.75 (c), so a gets none.
    assert apportion(10, {"a": 4, "b": 2, "c": 4 / 3}) == {"a": 5, "b": 3, "c": 2}


def test_ties_are_broken_by_key_not_by_dict_order():
    first = apportion(10, {"a": 1, "b": 1, "c": 1})
    second = apportion(10, {"c": 1, "b": 1, "a": 1})

    assert first == second == {"a": 4, "b": 3, "c": 3}


def test_zero_weight_candidates_get_zero_but_are_listed():
    counts = apportion(100, {"possible": 1, "ruled_out": 0})

    assert counts == {"possible": 100, "ruled_out": 0}


def test_total_zero_gives_all_zero():
    assert apportion(0, {"a": 1, "b": 2}) == {"a": 0, "b": 0}


def test_no_positive_weight_is_an_error():
    with pytest.raises(ValueError):
        apportion(10, {"a": 0, "b": 0})


def test_negative_total_is_an_error():
    with pytest.raises(ValueError):
        apportion(-1, {"a": 1})
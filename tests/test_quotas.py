import pytest

from engine.quotas import seeded_quotas

EXPECTED = {"big": 90.0, "mid": 7.6, "rare": 2.4}  # adds up to 100


def test_counts_add_up_to_the_total():
    for seed in range(100):
        assert sum(seeded_quotas(seed, ("x",), EXPECTED, 100).values()) == 100


def test_the_whole_part_is_guaranteed():
    for seed in range(100):
        counts = seeded_quotas(seed, ("x",), EXPECTED, 100)

        assert counts["mid"] in (7, 8)
        assert counts["rare"] in (2, 3)


def test_the_fraction_becomes_a_chance():
    eights = sum(
        seeded_quotas(seed, ("x",), EXPECTED, 100)["mid"] == 8 for seed in range(2000)
    )

    assert 0.56 < eights / 2000 < 0.64  # 0.6 expected


def test_a_rare_candidate_appears_by_chance():
    expected = {"big": 99.7, "rare": 0.3}

    hits = sum(
        seeded_quotas(seed, ("x",), expected, 100)["rare"] == 1 for seed in range(2000)
    )

    assert 0.25 < hits / 2000 < 0.35


def test_zero_expected_stays_zero():
    for seed in range(50):
        assert seeded_quotas(seed, ("x",), {"a": 5.0, "b": 0.0}, 5) == {"a": 5, "b": 0}


def test_results_are_repeatable_and_differ_between_seeds():
    assert seeded_quotas(1, ("x",), EXPECTED, 100) == seeded_quotas(1, ("x",), EXPECTED, 100)

    results = {
        tuple(sorted(seeded_quotas(seed, ("x",), EXPECTED, 100).items()))
        for seed in range(20)
    }
    assert len(results) > 1


def test_tiny_populations_never_give_negative_counts():
    expected = {key: 0.5 for key in "abcd"}  # many rare candidates, one person

    for seed in range(200):
        counts = seeded_quotas(seed, ("x",), expected, 1)

        assert sum(counts.values()) == 1
        assert all(count >= 0 for count in counts.values())


def test_the_order_of_the_dict_does_not_matter():
    assert seeded_quotas(1, ("x",), {"a": 1.5, "b": 2.5}, 4) == \
        seeded_quotas(1, ("x",), {"b": 2.5, "a": 1.5}, 4)
import pytest

from engine.faiths import MAX_FAITHS, choose_established, distribute_faiths, established_count


@pytest.mark.parametrize("followers, expected", [
    (0, 0),
    (1, 1),
    (10, 1),
    (100, 4),
    (1_000, 7),
    (10_000, 10),
    (1_000_000, MAX_FAITHS),
])
def test_established_count(followers, expected):
    assert established_count(followers) == expected


def test_established_count_never_falls_as_followers_grow():
    counts = [established_count(n) for n in range(1, 5000, 7)]

    assert counts == sorted(counts)


def test_followers_add_up_and_every_established_faith_has_some():
    weights = {f"god{i:02d}": 10 + i for i in range(30)}

    counts = distribute_faiths(5, "deities", 1200, weights)

    assert sum(counts.values()) == 1200
    assert sum(1 for c in counts.values() if c) == established_count(1200)


def test_the_same_seed_gives_the_same_faiths():
    weights = {f"god{i:02d}": 10 + i for i in range(30)}

    assert distribute_faiths(9, "deities", 500, weights) == distribute_faiths(9, "deities", 500, weights)


def test_zero_weight_candidates_are_never_established():
    weights = {"a": 1, "b": 0, "c": 1}

    for seed in range(100):
        assert distribute_faiths(seed, "deities", 50, weights)["b"] == 0


def test_heavier_candidates_are_chosen_more_often():
    weights = {"heavy": 100, "light": 1, "other": 1, "more": 1}

    # Ten followers support one faith, so the draw is a single weighted pick.
    wins = sum(
        distribute_faiths(seed, "deities", 10, weights)["heavy"] > 0 for seed in range(500)
    )

    assert wins > 450


def test_no_positive_weight_is_an_error():
    with pytest.raises(ValueError):
        distribute_faiths(1, "deities", 10, {"a": 0})


def test_zero_followers_gives_zero_everywhere():
    assert distribute_faiths(1, "deities", 0, {"a": 1, "b": 2}) == {"a": 0, "b": 0}


def test_choose_established_never_repeats_a_candidate():
    weights = {f"god{i:02d}": 1 + i for i in range(30)}

    chosen = choose_established(1, "deities", weights, 12)

    assert len(chosen) == len(set(chosen)) == 12


def test_choose_established_returns_all_when_candidates_run_out():
    assert sorted(choose_established(1, "deities", {"a": 1, "b": 1}, 5)) == ["a", "b"]
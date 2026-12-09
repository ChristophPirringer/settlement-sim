import pytest

from engine.faiths import (
    PATRON_SHARE,
    choose_established,
    distribute_faiths,
    racial_patrons,
)

AFFINITIES = {
    "gruumsh": ["orc", "half-orc"],
    "corellon": ["elf", "half-elf"],
    "moradin": ["dwarf"],
    "pelor": [],
}
WEIGHTS = {"gruumsh": 300.0, "corellon": 150.0, "moradin": 100.0, "pelor": 100.0}


def test_a_sizeable_race_gets_its_patron():
    assert racial_patrons({"half-orc": 0.5, "human": 0.5}, AFFINITIES, WEIGHTS) == ["gruumsh"]


def test_small_races_get_no_patron():
    assert racial_patrons({"half-orc": 0.05, "human": 0.95}, AFFINITIES, WEIGHTS) == []


def test_the_threshold_itself_counts():
    assert racial_patrons({"dwarf": PATRON_SHARE, "human": 1 - PATRON_SHARE}, AFFINITIES, WEIGHTS) == ["moradin"]


def test_dominant_races_always_get_a_patron():
    shares = {"dwarf": 0.02, "human": 0.98}

    assert racial_patrons(shares, AFFINITIES, WEIGHTS) == []
    assert racial_patrons(shares, AFFINITIES, WEIGHTS, always=["dwarf"]) == ["moradin"]


def test_an_absent_dominant_race_gets_nothing():
    assert racial_patrons({"dwarf": 0.0, "human": 1.0}, AFFINITIES, WEIGHTS, always=["dwarf"]) == []


def test_deities_that_are_ruled_out_are_skipped():
    affinities = {"a": ["x"], "b": ["x"]}

    assert racial_patrons({"x": 1.0}, affinities, {"a": 0, "b": 5}) == ["b"]
    assert racial_patrons({"x": 1.0}, affinities, {"a": 0, "b": 0}) == []


def test_the_strongest_candidate_is_the_patron_and_ties_go_by_name():
    affinities = {"a": ["x"], "b": ["x"]}

    assert racial_patrons({"x": 1.0}, affinities, {"a": 5, "b": 9}) == ["b"]
    assert racial_patrons({"x": 1.0}, affinities, {"a": 5, "b": 5}) == ["a"]


def test_races_that_share_a_patron_give_only_one():
    shares = {"elf": 0.3, "half-elf": 0.3, "human": 0.4}

    assert racial_patrons(shares, AFFINITIES, WEIGHTS) == ["corellon"]


def test_patrons_are_listed_strongest_first():
    shares = {"half-orc": 0.4, "dwarf": 0.3, "elf": 0.3}

    assert racial_patrons(shares, AFFINITIES, WEIGHTS) == ["gruumsh", "corellon", "moradin"]


def test_a_race_without_a_tied_deity_has_no_patron():
    assert racial_patrons({"human": 1.0}, AFFINITIES, WEIGHTS) == []


def test_patrons_are_always_established():
    weights = {f"god{i:02d}": 100 for i in range(30)}
    weights["gruumsh"] = 1  # a deity that the draw would almost never pick

    for seed in range(100):
        counts = distribute_faiths(seed, "deities", 200, weights, patrons=["gruumsh"])

        assert counts["gruumsh"] >= 1


def test_without_patrons_a_very_light_deity_is_rarely_established():
    weights = {f"god{i:02d}": 100 for i in range(30)}
    weights["gruumsh"] = 1

    hits = sum(
        distribute_faiths(seed, "deities", 200, weights)["gruumsh"] > 0
        for seed in range(100)
    )

    assert hits < 10


def test_more_patrons_than_the_formula_raise_the_number_of_faiths():
    weights = {key: 10 for key in "abcde"}

    # Ten followers support one faith by the formula; three patrons need three.
    counts = distribute_faiths(1, "deities", 10, weights, patrons=["a", "b", "c"])

    assert {key for key, count in counts.items() if count} == {"a", "b", "c"}
    assert sum(counts.values()) == 10


def test_more_patrons_than_followers_keep_the_strongest():
    weights = {"a": 9, "b": 5, "c": 1, "d": 50}

    counts = distribute_faiths(1, "deities", 2, weights, patrons=["a", "b", "c"])

    assert {key for key, count in counts.items() if count} == {"a", "b"}
    assert sum(counts.values()) == 2


def test_patrons_that_cannot_exist_are_ignored():
    counts = distribute_faiths(1, "deities", 20, {"a": 1, "b": 0}, patrons=["b", "unknown"])

    assert counts == {"a": 20, "b": 0}


def test_followers_add_up_with_patrons():
    weights = {f"god{i:02d}": 10 + i for i in range(20)}

    counts = distribute_faiths(3, "deities", 777, weights, patrons=["god01", "god02"])

    assert sum(counts.values()) == 777


def test_choose_established_keeps_the_required_ones():
    weights = {key: 1 for key in "abcdefgh"}

    chosen = choose_established(1, "x", weights, 4, required=["c", "f"])

    assert len(chosen) == len(set(chosen)) == 4
    assert {"c", "f"} <= set(chosen)


def test_required_candidates_beyond_the_count_are_cut():
    assert choose_established(1, "x", {key: 1 for key in "abcdefgh"}, 1, required=["c", "f"]) == ["c"]
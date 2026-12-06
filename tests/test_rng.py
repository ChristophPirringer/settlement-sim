import pytest

from engine.rng import make_rng, weighted_choice


def test_same_seed_and_parts_give_same_numbers():
    a = make_rng(42, "names", "elf")
    b = make_rng(42, "names", "elf")
    assert [a.random() for _ in range(5)] == [b.random() for _ in range(5)]


def test_different_seeds_give_different_numbers():
    assert make_rng(1, "names").random() != make_rng(2, "names").random()


def test_different_parts_give_different_streams():
    assert make_rng(42, "person", 1).random() != make_rng(42, "person", 2).random()


def test_parts_cannot_be_confused():
    # One label "a:b" must not collide with two labels "a" and "b".
    assert make_rng(1, "a:b").random() != make_rng(1, "a", "b").random()


def test_streams_do_not_affect_each_other():
    """Using one stream a lot must not change what another one produces."""
    shops_alone = make_rng(42, "shops").random()

    temples = make_rng(42, "temples")
    for _ in range(100):
        temples.random()

    assert make_rng(42, "shops").random() == shops_alone


def test_weighted_choice_follows_the_weights():
    rng = make_rng(7, "test")
    picks = [weighted_choice(rng, {"common": 9, "rare": 1}) for _ in range(10_000)]

    share = picks.count("common") / len(picks)
    assert 0.88 < share < 0.92  # expected 0.90


def test_weighted_choice_never_picks_zero_or_negative_weights():
    rng = make_rng(7, "test")
    picks = {weighted_choice(rng, {"a": 0, "b": 1, "c": -5}) for _ in range(200)}

    assert picks == {"b"}


def test_weighted_choice_does_not_depend_on_dict_order():
    first = weighted_choice(make_rng(3, "x"), {"a": 1, "b": 1, "c": 1})
    second = weighted_choice(make_rng(3, "x"), {"c": 1, "b": 1, "a": 1})

    assert first == second


def test_weighted_choice_rejects_an_empty_choice():
    rng = make_rng(1, "x")
    with pytest.raises(ValueError):
        weighted_choice(rng, {})
    with pytest.raises(ValueError):
        weighted_choice(rng, {"a": 0})
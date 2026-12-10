import pytest

from engine.races import dominant_share, noisy_dominant_share, race_weights

BASE = {"human": 79, "halfling": 9, "elf": 5, "dwarf": 3, "gnome": 2,
        "half-elf": 1, "half-orc": 1}


def test_a_given_share_replaces_the_sliders_share():
    weights = race_weights(0, ["human"], BASE, share=0.9)

    assert weights["human"] == pytest.approx(0.9)
    assert sum(weights.values()) == pytest.approx(1.0)


def test_a_given_split_divides_the_share_unequally():
    weights = race_weights(50, ["human", "elf"], BASE, share=0.8, split={"human": 3, "elf": 1})

    assert weights["human"] == pytest.approx(0.6)
    assert weights["elf"] == pytest.approx(0.2)
    assert sum(weights.values()) == pytest.approx(1.0)


def test_the_share_does_not_matter_without_minorities():
    assert race_weights(50, ["a"], {"a": 10}, share=0.5) == {"a": 1.0}


def test_the_split_must_cover_every_dominant_race():
    with pytest.raises(ValueError):
        race_weights(50, ["human", "elf"], BASE, split={"human": 1})


def test_the_split_weights_must_be_above_zero():
    with pytest.raises(ValueError):
        race_weights(50, ["human", "elf"], BASE, split={"human": 1, "elf": 0})


def test_the_noisy_share_is_repeatable():
    assert noisy_dominant_share(5, 50, 0.25) == noisy_dominant_share(5, 50, 0.25)


def test_no_spread_gives_the_sliders_share():
    assert noisy_dominant_share(5, 50, 0) == dominant_share(50)


@pytest.mark.parametrize("homogeneity, expected", [(0, 0.37), (50, 0.79), (100, 0.98)])
def test_the_noisy_share_is_centred_on_the_sliders_share(homogeneity, expected):
    shares = sorted(noisy_dominant_share(seed, homogeneity, 0.25) for seed in range(1001))

    assert shares[500] == pytest.approx(expected, abs=0.02)  # the median


def test_the_noisy_share_stays_between_zero_and_one():
    for homogeneity in (0, 50, 100):
        for seed in range(300):
            assert 0 < noisy_dominant_share(seed, homogeneity, 0.25) < 1


def test_more_homogeneity_means_a_higher_share_on_average_and_for_every_seed():
    def mean(homogeneity):
        return sum(noisy_dominant_share(seed, homogeneity, 0.25) for seed in range(300)) / 300

    assert mean(0) < mean(50) < mean(100)
    for seed in range(100):
        assert noisy_dominant_share(seed, 40, 0.25) < noisy_dominant_share(seed, 60, 0.25)


def test_different_seeds_give_different_shares():
    assert len({noisy_dominant_share(seed, 50, 0.25) for seed in range(20)}) > 15


def test_a_negative_spread_is_rejected():
    with pytest.raises(ValueError):
        noisy_dominant_share(1, 50, -0.1)
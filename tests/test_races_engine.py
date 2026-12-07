import pytest

from engine.races import dominant_share, race_weights

# The same proportions as the seed data.
BASE = {"human": 79, "halfling": 9, "elf": 5, "dwarf": 3, "gnome": 2,
        "half-elf": 1, "half-orc": 1}


@pytest.mark.parametrize("homogeneity, expected", [(0, 0.37), (50, 0.79), (100, 0.98)])
def test_dominant_share_hits_the_anchor_points(homogeneity, expected):
    assert dominant_share(homogeneity) == pytest.approx(expected)


def test_dominant_share_rises_with_homogeneity():
    shares = [dominant_share(value) for value in range(0, 101, 10)]

    assert shares == sorted(shares)
    assert len(set(shares)) == len(shares)  # strictly rising, no flat stretches


def test_dominant_share_rejects_out_of_range_values():
    with pytest.raises(ValueError):
        dominant_share(101)
    with pytest.raises(ValueError):
        dominant_share(-1)


def test_race_weights_add_up_to_one():
    assert sum(race_weights(30, ["dwarf"], BASE).values()) == pytest.approx(1.0)


def test_dominant_races_share_equally():
    weights = race_weights(50, ["human", "elf"], BASE)

    assert weights["human"] == pytest.approx(0.395)  # 79% split between two
    assert weights["elf"] == pytest.approx(0.395)


def test_minorities_follow_their_base_weights():
    weights = race_weights(50, ["human"], BASE)

    # The other six races share the remaining 21% in the ratio 9 : 5 : 3 : 2 : 1 : 1.
    assert weights["halfling"] == pytest.approx(0.09)
    assert weights["elf"] == pytest.approx(0.05)


def test_all_races_dominant_takes_everything():
    weights = race_weights(0, list(BASE), BASE)

    assert sum(weights.values()) == pytest.approx(1.0)
    assert all(w == pytest.approx(1 / 7) for w in weights.values())


def test_dominant_races_must_be_present_and_known():
    with pytest.raises(ValueError):
        race_weights(50, [], BASE)
    with pytest.raises(ValueError):
        race_weights(50, ["orc"], BASE)


def test_zero_weight_minorities_get_nothing():
    weights = race_weights(50, ["a"], {"a": 10, "b": 0, "c": 5})

    assert weights["b"] == 0
    assert weights["c"] == pytest.approx(0.21)
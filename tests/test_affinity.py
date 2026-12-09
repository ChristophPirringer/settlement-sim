import pytest

from engine.affinity import (
    AFFINITY_FLOOR,
    AFFINITY_PEAK,
    AFFINITY_PEAK_SHARE,
    AFFINITY_SATURATION,
    affinity_multiplier,
)


def test_universal_deities_are_not_affected():
    assert affinity_multiplier([], {"human": 1.0}) == 1.0


def test_unknown_races_mean_the_affinity_is_ignored():
    assert affinity_multiplier(["dwarf"], None) == 1.0


def test_absent_races_give_the_floor():
    assert affinity_multiplier(["dwarf"], {"human": 1.0}) == pytest.approx(AFFINITY_FLOOR)
    # A race that does not exist in the database at all counts as absent.
    assert affinity_multiplier(["dragon"], {"human": 1.0}) == pytest.approx(AFFINITY_FLOOR)


def test_the_saturation_share_gives_the_normal_weight():
    assert affinity_multiplier(["dwarf"], {"dwarf": AFFINITY_SATURATION}) == pytest.approx(1.0)


def test_halfway_to_saturation_gives_the_middle_value():
    halfway = AFFINITY_SATURATION / 2

    assert affinity_multiplier(["dwarf"], {"dwarf": halfway}) == pytest.approx(
        (1 + AFFINITY_FLOOR) / 2
    )


def test_several_tied_races_add_their_shares():
    shares = {"elf": 0.1, "half-elf": 0.15}

    assert affinity_multiplier(["elf", "half-elf"], shares) == pytest.approx(1.0)


def test_the_multiplier_never_falls_as_the_share_rises():
    values = [
        affinity_multiplier(["dwarf"], {"dwarf": percent / 100})
        for percent in range(0, 101, 5)
    ]

    assert values == sorted(values)


def test_a_larger_share_raises_the_weight_above_normal():
    halfway_up = (AFFINITY_SATURATION + AFFINITY_PEAK_SHARE) / 2

    assert affinity_multiplier(["dwarf"], {"dwarf": halfway_up}) == pytest.approx(
        (1 + AFFINITY_PEAK) / 2
    )


def test_the_boost_stops_at_the_peak():
    assert affinity_multiplier(["dwarf"], {"dwarf": AFFINITY_PEAK_SHARE}) == pytest.approx(AFFINITY_PEAK)
    assert affinity_multiplier(["dwarf"], {"dwarf": 1.0}) == pytest.approx(AFFINITY_PEAK)


def test_the_curve_has_no_jump_at_the_saturation_share():
    below = affinity_multiplier(["dwarf"], {"dwarf": AFFINITY_SATURATION - 0.0001})
    above = affinity_multiplier(["dwarf"], {"dwarf": AFFINITY_SATURATION + 0.0001})

    assert below == pytest.approx(1.0, abs=0.01)
    assert above == pytest.approx(1.0, abs=0.01)
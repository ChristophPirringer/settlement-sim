import math

import pytest

from engine.noise import NOISE, jitter, jitter_weights


def test_jitter_is_repeatable_and_depends_on_every_part():
    assert jitter(1, "races", "elf", 0.25) == jitter(1, "races", "elf", 0.25)
    assert jitter(1, "races", "elf", 0.25) != jitter(2, "races", "elf", 0.25)
    assert jitter(1, "races", "elf", 0.25) != jitter(1, "classes", "elf", 0.25)
    assert jitter(1, "races", "elf", 0.25) != jitter(1, "races", "dwarf", 0.25)


def test_no_spread_means_no_change():
    assert jitter(1, "x", "a", 0) == 1.0


def test_a_negative_spread_is_rejected():
    with pytest.raises(ValueError):
        jitter(1, "x", "a", -0.1)


def test_jitter_is_always_positive_and_centred_on_one():
    factors = sorted(jitter(seed, "x", "a", 0.25) for seed in range(2001))

    assert factors[0] > 0
    assert 0.97 < factors[1000] < 1.03  # the median


def test_the_spread_sets_the_size_of_the_variation():
    def width(spread):
        logs = [math.log(jitter(seed, "x", "a", spread)) for seed in range(2000)]
        mean = sum(logs) / len(logs)
        return math.sqrt(sum((value - mean) ** 2 for value in logs) / len(logs))

    assert 0.23 < width(0.25) < 0.27
    assert width(0.05) < width(0.25)


def test_zero_weights_stay_zero():
    result = jitter_weights(1, "x", {"a": 0, "b": 5}, 0.3)

    assert result["a"] == 0
    assert result["b"] > 0


def test_skipped_keys_are_not_changed():
    result = jitter_weights(1, "x", {"a": 10, "b": 5}, 0.3, skip=["a"])

    assert result["a"] == 10
    assert result["b"] != 5


def test_keep_total_keeps_the_total_of_the_changed_weights():
    weights = {"a": 9, "b": 5, "c": 3, "keep": 50}

    result = jitter_weights(1, "x", weights, 0.3, skip=["keep"], keep_total=True)

    assert result["keep"] == 50
    assert sum(result[key] for key in "abc") == pytest.approx(17)
    assert result != weights  # the weights moved against each other


def test_a_candidates_factor_does_not_depend_on_the_others():
    alone = jitter_weights(1, "x", {"a": 10}, 0.3)
    together = jitter_weights(1, "x", {"a": 10, "b": 5, "c": 1}, 0.3)

    assert alone["a"] == together["a"]


def test_the_order_of_the_dict_does_not_matter():
    assert jitter_weights(1, "x", {"a": 1, "b": 2}, 0.3) == \
        jitter_weights(1, "x", {"b": 2, "a": 1}, 0.3)


def test_the_noise_settings_cover_every_use():
    assert set(NOISE) == {
        "races", "faiths", "classes", "level_ratio", "age_groups",
        "dominant_share", "dominant_split",
    }
    assert all(0 <= spread <= 1 for spread in NOISE.values())
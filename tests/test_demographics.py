import pytest

from engine.demographics import community_size, devout_population


@pytest.mark.parametrize("population, expected", [
    (5, "Thorp"), (20, "Thorp"),
    (21, "Hamlet"), (60, "Hamlet"),
    (61, "Village"), (200, "Village"),
    (201, "Small town"), (2_000, "Small town"),
    (2_001, "Large town"), (5_000, "Large town"),
    (5_001, "Small city"), (12_000, "Small city"),
    (12_001, "Large city"), (25_000, "Large city"),
    (25_001, "Metropolis"), (2_000_000, "Metropolis"),
])
def test_community_size_boundaries(population, expected):
    assert community_size(population) == expected


def test_community_size_rejects_nonsense():
    with pytest.raises(ValueError):
        community_size(0)

@pytest.mark.parametrize("religiosity, expected", [
    (0, 200),     # 20% follow a deity
    (50, 600),    # 60%
    (100, 1000),  # everybody
])
def test_devout_population_rises_with_religiosity(religiosity, expected):
    assert devout_population(1000, religiosity) == expected


def test_devout_population_rejects_out_of_range_religiosity():
    with pytest.raises(ValueError):
        devout_population(1000, 101)
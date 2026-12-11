import pytest

from engine.demographics import community_size, devout_population


@pytest.mark.parametrize("population, expected", [
    (5, "Thorp"), (20, "Thorp"), (80, "Thorp"),
    (81, "Hamlet"), (400, "Hamlet"),
    (401, "Village"), (900, "Village"),
    (901, "Small town"), (2_000, "Small town"),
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

def test_size_minimum_is_the_first_population_of_each_category():
    from engine.demographics import COMMUNITY_SIZE_NAMES, community_size, size_minimum

    assert size_minimum(COMMUNITY_SIZE_NAMES[0]) == 1
    for name in COMMUNITY_SIZE_NAMES[1:]:
        low = size_minimum(name)
        assert community_size(low) == name
        assert community_size(low - 1) != name


def test_size_minimum_rejects_unknown_names():
    import pytest
    from engine.demographics import size_minimum

    with pytest.raises(ValueError):
        size_minimum("Megalopolis")

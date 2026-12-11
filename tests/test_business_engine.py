import pytest

from engine.businesses import business_count, expected_count, sv_factor


def test_sv_factor_stays_within_the_pdfs_range():
    for seed in range(500):
        assert 0.8 - 1e-9 <= sv_factor(seed, "inns") <= 2.0 + 1e-9


def test_sv_factor_averages_about_1_4():
    # 4d4 averages 10, so the average adjustment is (10 - 6) x 10% = +40%.
    mean = sum(sv_factor(seed, "inns") for seed in range(3000)) / 3000

    assert 1.37 < mean < 1.43


def test_sv_factor_is_repeatable_and_differs_between_businesses():
    assert sv_factor(7, "inns") == sv_factor(7, "inns")

    slugs = ["inns", "bakers", "masons", "tanners", "cutlers", "weavers",
             "coopers", "barbers", "tailors", "painters"]
    assert len({sv_factor(7, slug) for slug in slugs}) > 1


def test_expected_count_follows_the_pdfs_arithmetic():
    # 20,000 people and a support value of 500 give 40 businesses.
    assert expected_count(20_000, 500, 1.0, 1.0) == pytest.approx(40)
    # The PDF's example: spice merchants (SV 1,400) adjusted by +30% become 1,820.
    assert expected_count(18_200, 1400, 1.3, 1.0) == pytest.approx(10)
    # A rule multiplier of 1.5 gives half as many again.
    assert expected_count(20_000, 500, 1.0, 1.5) == pytest.approx(60)


def test_a_ruled_out_business_has_a_count_of_zero():
    assert business_count(1, "fishmongers", 1_000_000, 1200, 0) == 0


def test_the_whole_part_is_guaranteed():
    # 1,000,000 people with an SV of 1,000: expected 500 to 1,250, depending on the seed.
    for seed in range(50):
        assert 500 <= business_count(seed, "inns", 1_000_000, 1000, 1.0) <= 1251


def test_counts_average_out_to_the_expected_value():
    total_count = 0
    total_expected = 0.0
    for seed in range(3000):
        factor = sv_factor(seed, "inns")
        total_expected += expected_count(5000, 2000, factor, 1.0)
        total_count += business_count(seed, "inns", 5000, 2000, 1.0)

    assert total_count == pytest.approx(total_expected, rel=0.03)


def test_the_same_seed_gives_the_same_count():
    assert business_count(5, "inns", 3000, 2000, 1.0) == business_count(5, "inns", 3000, 2000, 1.0)


def test_more_people_never_means_fewer_businesses():
    for seed in range(100):
        counts = [business_count(seed, "inns", people, 2000, 1.0)
                  for people in range(100, 20_001, 100)]

        assert counts == sorted(counts)


def test_invalid_support_values_are_rejected():
    with pytest.raises(ValueError):
        expected_count(1000, 0, 1.0, 1.0)

def test_a_basic_is_guaranteed_from_its_size_up():
    # An expected count of 0.01: almost never one by chance.
    counts = [business_count(seed, "mills", 10, 1000, 1.0, basic_from=10) for seed in range(50)]
    assert all(count >= 1 for count in counts)


def test_a_basic_is_not_guaranteed_below_its_size():
    counts = [business_count(seed, "mills", 9, 1000, 1.0, basic_from=10) for seed in range(50)]
    assert sum(counts) < 5


def test_a_basic_never_overrides_a_requirement():
    assert business_count(1, "fishing-boats", 500, 700, 0.0, basic_from=10) == 0


def test_a_basic_never_lowers_the_count():
    for seed in range(20):
        plain = business_count(seed, "mills", 5000, 600, 1.0)
        assert business_count(seed, "mills", 5000, 600, 1.0, basic_from=10) == plain

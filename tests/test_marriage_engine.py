import random

import pytest

from engine.marriage import (
    AGE_SPREAD,
    COURTING,
    COURTING_MINIMUM,
    EXPECTED_GAP,
    FEMALE,
    MALE,
    MARRIAGE_MINIMUM,
    MARRIED,
    PAIRED,
    SAME_SEX_SHARE,
    SINGLE,
    STATUS_SHARES,
    STATUSES,
    WIDOWED,
    WINDOW,
    assign_marriages,
    intended_status,
    life_position,
    marriage_rate_factor,
    match_couples,
    match_within,
    may_have_children,
    mixed_marriage_weight,
    seeks_same_sex,
)
from engine.people import ADULT, MIDDLE, OLD, VENERABLE

GROUP_RANGES = {ADULT: (0, 20), MIDDLE: (20, 38), OLD: (38, 55), VENERABLE: (55, 70)}


def population(seed, sizes, low=0.0, high=50.0):
    """Men and women of the given races, with random positions, as match_couples
    wants them. sizes: dict of race -> (number of men, number of women)."""
    rng = random.Random(seed)
    men, women, index = [], [], 0
    for race, (male_count, female_count) in sizes.items():
        for _ in range(male_count):
            men.append((index, race, rng.uniform(low, high)))
            index += 1
        for _ in range(female_count):
            women.append((index, race, rng.uniform(low, high)))
            index += 1
    return men, women


def adults(seed, per_group=300, races=("a", "a", "a", "b")):
    """People of all four age groups, as assign_marriages wants them."""
    rng = random.Random(seed)
    people, index = [], 0
    for group, (low, high) in GROUP_RANGES.items():
        for _ in range(per_group):
            people.append(
                (index, rng.choice((FEMALE, MALE)), group, rng.choice(races), rng.uniform(low, high))
            )
            index += 1
    return people


def mixed_count(couples, men, women):
    race_of = {index: race for index, race, _ in men + women}
    return sum(1 for man, woman in couples if race_of[man] != race_of[woman])


def test_life_position_scales_to_a_human_adult_life():
    assert life_position(15, 15, 70) == 0
    assert life_position(70, 15, 70) == 55
    assert life_position(40, 15, 70) == pytest.approx(25)


def test_equivalent_ages_across_races():
    # An elf of 175 and a human of 30 are at the same stage of life.
    assert life_position(175, 110, 350) == pytest.approx(life_position(30, 15, 70), abs=0.5)


def test_life_position_rejects_bad_brackets():
    with pytest.raises(ValueError):
        life_position(30, 70, 15)


@pytest.mark.parametrize("acceptance, expected", [
    (0, 0.0), (25, 0.015), (50, 0.03), (75, 0.265), (100, 0.5),
])
def test_mixed_weight_at_the_anchors_and_between(acceptance, expected):
    assert mixed_marriage_weight(acceptance) == pytest.approx(expected)


def test_mixed_weight_rejects_out_of_range_values():
    with pytest.raises(ValueError):
        mixed_marriage_weight(-1)
    with pytest.raises(ValueError):
        mixed_marriage_weight(101)


def test_status_shares_add_up_to_one():
    assert set(STATUS_SHARES) == {ADULT, MIDDLE, OLD, VENERABLE}
    for shares in STATUS_SHARES.values():
        assert set(shares) == set(STATUSES)
        assert sum(shares.values()) == pytest.approx(1.0)


def test_intended_status_rejects_an_unknown_age_group():
    with pytest.raises(ValueError):
        intended_status(1, 1, "ancient", 10.0, 1.0)


def test_intended_status_is_repeatable():
    assert intended_status(3, 7, MIDDLE, 20.0, 1.0) == intended_status(3, 7, MIDDLE, 20.0, 1.0)


def test_nobody_under_the_courting_minimum_has_a_partner():
    for index in range(200):
        assert intended_status(1, index, ADULT, COURTING_MINIMUM - 0.1, 1.0) == SINGLE


def test_the_young_court_instead_of_marrying():
    draws = [intended_status(1, index, ADULT, MARRIAGE_MINIMUM - 0.1, 1.0) for index in range(400)]

    assert set(draws) == {SINGLE, COURTING}
    # Those who would marry court instead: 0.14 + 0.58 of them.
    assert 0.65 < draws.count(COURTING) / 400 < 0.80


def test_courting_is_commonest_among_young_adults():
    def courting_share(group):
        draws = [intended_status(1, index, group, 20.0, 1.0) for index in range(2000)]
        return draws.count(COURTING) / 2000

    shares = [courting_share(group) for group in (ADULT, MIDDLE, OLD, VENERABLE)]
    assert shares == sorted(shares, reverse=True)
    assert 0.11 < shares[0] < 0.17  # the table says 0.14


def test_the_adult_married_share_follows_the_table():
    draws = [intended_status(1, index, ADULT, 10.0, 1.0) for index in range(4000)]

    assert 0.56 < draws.count(MARRIED) / 4000 < 0.64  # the table says 0.60


def test_widowed_shares_rise_with_age():
    shares = []
    for group in (ADULT, MIDDLE, OLD, VENERABLE):
        draws = [intended_status(1, index, group, 20.0, 1.0) for index in range(2000)]
        shares.append(draws.count(WIDOWED) / 2000)

    assert shares == sorted(shares)
    assert shares[0] < 0.05
    assert shares[-1] > 0.5


def test_a_higher_rate_factor_means_more_marriages():
    def married_share(factor):
        draws = [intended_status(1, index, MIDDLE, 20.0, factor) for index in range(2000)]
        return draws.count(MARRIED) / 2000

    assert married_share(2.0) > married_share(0.5) + 0.1


def test_the_rate_factor_varies_around_one():
    factors = sorted(marriage_rate_factor(seed) for seed in range(1001))

    assert factors[0] > 0
    assert 0.97 < factors[500] < 1.03  # the median
    assert marriage_rate_factor(4) == marriage_rate_factor(4)
    assert len(set(factors)) > 900


def test_nobody_has_two_partners():
    men, women = population(1, {"a": (100, 100), "b": (20, 20)})

    couples = match_couples(5, men, women, 0.03)

    assert len({man for man, _ in couples}) == len(couples)
    assert len({woman for _, woman in couples}) == len(couples)


def test_couples_are_close_in_age():
    men, women = population(2, {"a": (200, 200), "b": (40, 40)})
    position = {index: pos for index, _, pos in men + women}

    couples = match_couples(7, men, women, 0.03)

    gaps = [position[man] - position[woman] for man, woman in couples]
    assert len(couples) > 0.7 * len(men)
    assert all(abs(gap - EXPECTED_GAP) <= WINDOW + 1e-9 for gap in gaps)
    assert sum(abs(gap - EXPECTED_GAP) for gap in gaps) / len(gaps) < 6
    assert AGE_SPREAD * 3 == WINDOW


def test_no_acceptance_means_no_mixed_couples():
    men, women = population(3, {"a": (150, 150), "b": (30, 30)})

    couples = match_couples(5, men, women, 0)

    assert len(couples) > 50
    assert mixed_count(couples, men, women) == 0


def test_more_acceptance_means_more_mixed_couples():
    men, women = population(3, {"a": (150, 150), "b": (30, 30)})

    typical = mixed_count(match_couples(5, men, women, 0.03), men, women)
    open_minded = mixed_count(match_couples(5, men, women, 0.5), men, women)

    assert open_minded > typical
    assert open_minded >= 10


def test_minorities_mostly_marry_within_their_group():
    men, women = population(3, {"a": (200, 200), "b": (40, 40)})
    race_of = {index: race for index, race, _ in men + women}

    couples = match_couples(5, men, women, 0.03)

    involving_b = [(m, w) for m, w in couples if "b" in (race_of[m], race_of[w])]
    mixed_b = [(m, w) for m, w in involving_b if race_of[m] != race_of[w]]
    assert len(involving_b) > 5
    assert len(mixed_b) / len(involving_b) < 0.45


def test_matching_is_repeatable_and_depends_on_the_seed():
    men, women = population(4, {"a": (100, 100), "b": (20, 20)})

    assert match_couples(1, men, women, 0.03) == match_couples(1, men, women, 0.03)
    assert match_couples(1, men, women, 0.03) != match_couples(2, men, women, 0.03)


def test_without_women_there_are_no_couples():
    men, _ = population(4, {"a": (20, 0)})

    assert match_couples(1, men, [], 0.03) == []


def test_assigned_couples_are_consistent():
    people = adults(1)
    sex = {index: s for index, s, *_ in people}

    result = assign_marriages(5, people, 0.03)

    assert set(result) == set(sex)
    for index, (status, partner) in result.items():
        assert status in STATUSES
        if status in PAIRED:
            assert partner is not None and partner != index
            assert result[partner] == (status, index)  # same status, both ways
        else:
            assert partner is None


def test_there_are_courting_and_same_sex_couples():
    people = adults(1, per_group=600)
    sex = {index: s for index, s, *_ in people}

    result = assign_marriages(5, people, 0.03)

    pairs = {tuple(sorted((i, p))) for i, (status, p) in result.items() if p is not None}
    statuses = [result[a][0] for a, b in pairs]
    same_sex = [(a, b) for a, b in pairs if sex[a] == sex[b]]
    assert statuses.count(COURTING) > 20
    assert statuses.count(MARRIED) > statuses.count(COURTING)
    assert any(result[a][0] == MARRIED for a, _ in same_sex)
    assert any(result[a][0] == COURTING for a, _ in same_sex)
    # Roughly SAME_SEX_SHARE of the people looking, so a few percent of couples.
    assert 0.01 < len(same_sex) / len(pairs) < 0.10


def test_the_same_sex_share_follows_the_constant():
    share = sum(seeks_same_sex(1, index) for index in range(10000)) / 10000

    assert abs(share - SAME_SEX_SHARE) < 0.01
    assert seeks_same_sex(1, 17) == seeks_same_sex(1, 17)


def test_matching_within_one_group():
    people, _ = population(6, {"a": (150, 0), "b": (30, 0)})

    couples = match_within(5, people, 0.03, ("test",))

    partnered = [index for pair in couples for index in pair]
    assert len(couples) > 30
    assert len(partnered) == len(set(partnered))  # nobody twice
    assert all(a != b for a, b in couples)
    assert couples == match_within(5, people, 0.03, ("test",))
    assert match_within(5, [], 0.03, ("test",)) == []


def test_only_married_mixed_sex_couples_can_have_children():
    assert may_have_children(MARRIED, MALE, FEMALE)
    assert may_have_children(MARRIED, FEMALE, MALE)
    assert not may_have_children(MARRIED, FEMALE, FEMALE)
    assert not may_have_children(MARRIED, MALE, MALE)
    assert not may_have_children(COURTING, MALE, FEMALE)
    assert not may_have_children(SINGLE, MALE, None)
    assert not may_have_children(WIDOWED, FEMALE, None)


def test_assigned_widowhood_rises_with_age():
    people = adults(1, per_group=400)
    result = assign_marriages(5, people, 0.03)

    shares = []
    for group in (ADULT, MIDDLE, OLD, VENERABLE):
        members = [index for index, _, g, _, _ in people if g == group]
        shares.append(sum(result[i][0] == WIDOWED for i in members) / len(members))

    assert shares == sorted(shares)
    assert shares[0] < 0.1
    assert shares[-1] > 0.5


def test_assigned_couples_are_close_in_age():
    people = adults(1, per_group=400)
    position = {index: pos for index, _, _, _, pos in people}
    sex = {index: s for index, s, *_ in people}

    result = assign_marriages(5, people, 0.03)

    gaps = [
        position[index] - position[partner]
        for index, (status, partner) in result.items()
        if status == MARRIED and sex[index] == MALE and sex[partner] == FEMALE
    ]
    assert len(gaps) > 100
    assert all(abs(gap - EXPECTED_GAP) <= WINDOW + 1e-9 for gap in gaps)
    assert 0.5 < sum(gaps) / len(gaps) < 4.0  # husbands are a little older


def test_assignment_is_repeatable():
    people = adults(2)

    assert assign_marriages(9, people, 0.03) == assign_marriages(9, people, 0.03)
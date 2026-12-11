import pytest

from engine.employment import (
    CATEGORIES,
    CATEGORY_CLASSES,
    FARM_WORK,
    FARMING_SHARE,
    FILL_ORDER,
    LABOUR,
    MILITARY_WORK,
    MILITIA,
    class_weights,
    country_work,
    military_work,
    staff_businesses,
    staff_size,
    validate_class_weights,
)
from engine.demographics import COMMUNITY_SIZE_NAMES

CRAFT = ("craft", {"expert": 10, "commoner": 3})
MAGIC = ("magical", {"adept": 10, "wizard": 4})
LABOUR_JOB = ("labour", {"commoner": 10})


def people(counts, level=1):
    """[(index, class, level)] for {class: how many}."""
    result, index = [], 0
    for class_slug, count in counts.items():
        for _ in range(count):
            result.append((index, class_slug, level))
            index += 1
    return result


def test_every_category_has_class_weights_and_a_fill_rank():
    assert set(CATEGORY_CLASSES) == set(FILL_ORDER) == set(CATEGORIES)
    for weights in CATEGORY_CLASSES.values():
        validate_class_weights(weights)


def test_druids_never_do_craft_work():
    assert "druid" not in CATEGORY_CLASSES["craft"]
    assert "druid" not in CATEGORY_CLASSES["martial"]


def test_a_profession_override_replaces_its_category():
    assert class_weights("craft", {"wizard": 1}) == {"wizard": 1}
    assert class_weights("craft", {}) == CATEGORY_CLASSES["craft"]
    with pytest.raises(ValueError):
        class_weights("knitting", {})


def test_class_weight_validation():
    with pytest.raises(ValueError):
        validate_class_weights({"expert": 0})
    with pytest.raises(ValueError):
        validate_class_weights(["expert"])


def test_staff_size_stays_in_range_and_is_repeatable():
    sizes = [staff_size(1, ("mills", n), 2, 4) for n in range(100)]
    assert set(sizes) == {2, 3, 4}
    assert staff_size(1, ("mills", 7), 2, 4) == staff_size(1, ("mills", 7), 2, 4)
    with pytest.raises(ValueError):
        staff_size(1, ("mills", 1), 3, 2)


def test_places_only_go_to_fitting_classes():
    pool = people({"commoner": 50, "expert": 5, "druid": 5})
    class_of = {index: class_slug for index, class_slug, _ in pool}
    businesses = [(("smithy", n), "smith", ["smith"], 3) for n in range(1, 6)]

    jobs, owners = staff_businesses(1, businesses, pool, {"smith": CRAFT})

    assert len(jobs) == 15 and len(owners) == 5
    assert all(class_of[index] != "druid" for index in jobs)


def test_a_place_without_a_fitting_class_stays_empty():
    pool = people({"commoner": 20})
    jobs, owners = staff_businesses(
        1, [(("academy", 1), "wizard", ["wizard"], 3)], pool, {"wizard": MAGIC})

    assert jobs == {} and owners == {}


def test_nobody_has_two_jobs_and_owners_work_at_their_business():
    pool = people({"commoner": 30, "expert": 10})
    businesses = [(("smithy", n), "smith", ["smith", "hand"], 4) for n in range(1, 9)]

    jobs, owners = staff_businesses(2, businesses, pool, {"smith": CRAFT, "hand": LABOUR_JOB})

    assert len(jobs) == len(set(jobs))
    for key, owner in owners.items():
        assert jobs[owner] == (key, "smith")


def test_skilled_places_are_filled_first_so_experts_get_them():
    # Few experts: they should end up in the craft places, not as labourers.
    pool = people({"commoner": 200, "expert": 6})
    class_of = {index: class_slug for index, class_slug, _ in pool}
    businesses = [(("yard", n), "smith", ["smith", "hand"], 10) for n in range(1, 11)]

    jobs, _ = staff_businesses(3, businesses, pool, {"smith": CRAFT, "hand": LABOUR_JOB})

    experts = [profession for index, (_, profession) in jobs.items() if class_of[index] == "expert"]
    assert len(experts) == 6
    assert set(experts) == {"smith"}


def test_owners_tend_to_have_higher_levels():
    pool = [(i, "expert", 1) for i in range(100)] + [(100 + i, "expert", 5) for i in range(100)]
    businesses = [(("smithy", n), "smith", ["smith"], 1) for n in range(1, 41)]

    _, owners = staff_businesses(4, businesses, pool, {"smith": CRAFT})

    high = sum(1 for index in owners.values() if index >= 100)
    assert high > 30  # by chance alone it would be about 20


def test_staffing_is_repeatable():
    pool = people({"commoner": 40, "expert": 8})
    businesses = [(("smithy", n), "smith", ["smith", "hand"], 3) for n in range(1, 6)]
    weights = {"smith": CRAFT, "hand": LABOUR_JOB}

    assert staff_businesses(5, businesses, pool, weights) == staff_businesses(5, businesses, pool, weights)


def test_country_work_is_mostly_farming_in_small_places():
    def farming(size):
        draws = [country_work(1, index, size) for index in range(2000)]
        return sum(1 for d in draws if d in FARM_WORK) / 2000

    assert farming("Hamlet") > 0.85
    assert farming("Metropolis") < 0.15
    assert country_work(1, 5, "Village") in set(FARM_WORK) | {LABOUR}
    assert set(FARMING_SHARE) == set(COMMUNITY_SIZE_NAMES)


def test_military_work_follows_militarization():
    def militia(value):
        draws = [military_work(1, index, value) for index in range(2000)]
        assert set(draws) <= set(MILITARY_WORK)
        return draws.count(MILITIA) / 2000

    assert militia(0) == 0
    assert 0.35 < militia(50) < 0.5
    assert militia(100) > 0.55
    assert military_work(3, 7, 70) == military_work(3, 7, 70)
    with pytest.raises(ValueError):
        military_work(1, 1, 101)

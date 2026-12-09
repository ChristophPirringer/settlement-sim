"""Generating the basic traits of a settlement's adults. Pure Python, no Django.

PROVISIONAL numbers (my assumptions): change them here.
"""
from .apportion import apportion
from .noise import NOISE, jitter_weights
from .rng import make_rng

# The four age groups, named after the PHB aging categories.
ADULT = "adult"          # from the race's adulthood age up to middle age
MIDDLE = "middle"        # middle age up to old
OLD = "old"              # old up to venerable
VENERABLE = "venerable"  # venerable and beyond

# Share of the adult population in each group. Must add up to 1. Each
# settlement varies them a little (NOISE["age_groups"]).
AGE_GROUP_SHARES = ((ADULT, 0.60), (MIDDLE, 0.28), (OLD, 0.10), (VENERABLE, 0.02))

SEXES = ("female", "male")


def age_ranges(adulthood, middle, old, venerable):
    """The inclusive (lowest, highest) age of each group for one race.

    The venerable group is as long as the old group, as a stand-in for the
    race's random maximum age.
    """
    if not adulthood < middle < old < venerable:
        raise ValueError("Age brackets must be in increasing order.")
    return {
        ADULT: (adulthood, middle - 1),
        MIDDLE: (middle, old - 1),
        OLD: (old, venerable - 1),
        VENERABLE: (venerable, venerable + (venerable - old) - 1),
    }


def age_group_counts(seed, total):
    """How many of `total` adults are in each age group, exactly.

    The shares are varied a little per settlement, so one settlement can come
    out young and another old. The counts add up to `total`.
    """
    weights = jitter_weights(seed, "age-groups", dict(AGE_GROUP_SHARES), NOISE["age_groups"])
    return apportion(total, weights)


def person_traits(seed, index, ages, group):
    """Sex and age of the person with this index, who is in this age group.

    ages: the tuple (adulthood, middle, old, venerable) of the person's race.
    Each person has their own random stream, so a person never changes when
    another one does. The order of the draws below must not change.
    """
    rng = make_rng(seed, "person", index)
    sex = rng.choice(SEXES)
    low, high = age_ranges(*ages)[group]
    return sex, rng.randint(low, high)


def shuffled_slots(seed, label, counts):
    """A shuffled list with one key per person.

    counts: dict of key -> number of people. Person number i gets the key at
    position i. The result is the same for the same seed, label and counts,
    whatever the order of the dict.
    """
    slots = [key for key in sorted(counts) for _ in range(counts[key])]
    make_rng(seed, label).shuffle(slots)
    return slots


def race_order(seed, counts):
    """One race slug per inhabitant, shuffled."""
    return shuffled_slots(seed, "race-order", counts)


def age_group_order(seed, counts):
    """One age group per inhabitant, shuffled."""
    return shuffled_slots(seed, "age-order", counts)
"""Generating the basic traits of a settlement's adults. Pure Python, no Django.

PROVISIONAL numbers (my assumptions): change them here.
"""
from .rng import make_rng

# The four age groups, named after the PHB aging categories.
ADULT = "adult"          # from the race's adulthood age up to middle age
MIDDLE = "middle"        # middle age up to old
OLD = "old"              # old up to venerable
VENERABLE = "venerable"  # venerable and beyond

# Share of the adult population in each group. Must add up to 1.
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


def random_age(rng, ages):
    """Draw an age group by its share, then an age inside it.

    ages: the tuple (adulthood, middle, old, venerable) of one race.
    Returns (group, age).
    """
    ranges = age_ranges(*ages)
    roll = rng.random()
    running = 0.0
    for group, share in AGE_GROUP_SHARES:
        running += share
        if roll < running:
            break
    # If rounding left the roll just above the total, the loop ends with the
    # last group, which is the right answer anyway.
    low, high = ranges[group]
    return group, rng.randint(low, high)


def person_traits(seed, index, ages):
    """Sex, age group and age of the person with this index.

    Each person has their own random stream, so a person never changes when
    another one does. The order of the draws below must not change, or
    existing seeds would give different people.
    """
    rng = make_rng(seed, "person", index)
    sex = rng.choice(SEXES)
    group, age = random_age(rng, ages)
    return sex, group, age


def race_order(seed, counts):
    """A shuffled list with one race slug per inhabitant.

    counts: dict of race slug -> number of inhabitants. Person number i gets
    the race at position i. The result is the same for the same seed and
    counts, whatever the order of the dict.
    """
    slots = [slug for slug in sorted(counts) for _ in range(counts[slug])]
    make_rng(seed, "race-order").shuffle(slots)
    return slots
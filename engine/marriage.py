"""Marital status and couples of the adults of a settlement. Pure Python, no Django.

PROVISIONAL numbers (my assumptions): change them here.

Ages are compared in "human-equivalent years": how far a person is through
their race's adult life, scaled to a human's (adulthood at 15, venerable at 70).
An elf of 175 (adult at 110, venerable at 350) is about as far along as a human
of 30, so the two make a plausible couple.
"""
import bisect
import math

from .noise import jitter
from .people import ADULT, MIDDLE, OLD, VENERABLE
from .rng import make_rng, weighted_choice

# The values must match MaritalStatus in world/models.py.
SINGLE = "single"
MARRIED = "married"
WIDOWED = "widowed"
STATUSES = (SINGLE, MARRIED, WIDOWED)

# The values must match Sex in world/models.py.
FEMALE = "female"
MALE = "male"

# A human's adult life, from adulthood (15) to the venerable age (70), in years.
HUMAN_ADULT_YEARS = 55

# The status a person is aiming for, by age group. Each group adds up to 1.
STATUS_SHARES = {
    ADULT: {SINGLE: 0.38, MARRIED: 0.60, WIDOWED: 0.02},
    MIDDLE: {SINGLE: 0.10, MARRIED: 0.75, WIDOWED: 0.15},
    OLD: {SINGLE: 0.07, MARRIED: 0.55, WIDOWED: 0.38},
    VENERABLE: {SINGLE: 0.05, MARRIED: 0.35, WIDOWED: 0.60},
}

# Nobody younger than this (in human-equivalent years of adult life: 3 is a
# human of 18) is aiming to be married.
MARRIAGE_MINIMUM = 3.0

# How much the share of married people varies from settlement to settlement.
RATE_NOISE = 0.15

# Husbands are on average this many human-equivalent years older than their wives.
EXPECTED_GAP = 2.0
# The spread of the age difference around that average.
AGE_SPREAD = 4.0
# Nobody is matched whose age difference is more than three spreads from the average.
WINDOW = 3 * AGE_SPREAD

# How many candidates of each kind (own race, other races) a man meets.
CANDIDATES = 12
# How attractive "staying single" is next to a candidate of the same race and
# a perfect age. Candidates of other races count for less (see MIXED_ANCHORS).
NO_PARTNER_WEIGHT = 0.25
NO_PARTNER = None

# (slider value, weight of a candidate of another race compared with one of
# the man's own race). The curve is a straight line between neighbouring points.
MIXED_ANCHORS = [(0, 0.0), (50, 0.03), (100, 0.5)]


def life_position(age, adulthood, venerable):
    """How far a person is through their race's adult life, in human-equivalent years.

    0 at the race's adulthood age, HUMAN_ADULT_YEARS at its venerable age.
    """
    if venerable <= adulthood:
        raise ValueError("The venerable age must be above the adulthood age.")
    return (age - adulthood) / (venerable - adulthood) * HUMAN_ADULT_YEARS


def mixed_marriage_weight(acceptance):
    """How much a mixed couple counts compared with a same-race one (0 to 1).

    acceptance: the intermarriage slider, 0 to 100.
    """
    if not 0 <= acceptance <= 100:
        raise ValueError("Intermarriage acceptance must be between 0 and 100.")
    for (x0, y0), (x1, y1) in zip(MIXED_ANCHORS, MIXED_ANCHORS[1:]):
        if acceptance <= x1:
            return y0 + (y1 - y0) * (acceptance - x0) / (x1 - x0)


def marriage_rate_factor(seed):
    """A factor around 1 that raises or lowers the share of married people in
    one settlement."""
    return jitter(seed, "marital", "rate", RATE_NOISE)


def intended_status(seed, index, age_group, position, rate_factor):
    """The status a person is aiming for. Whether they become married also
    depends on finding a partner (see match_couples).

    position: the person's life_position.
    """
    try:
        shares = dict(STATUS_SHARES[age_group])
    except KeyError:
        raise ValueError(f"Unknown age group: {age_group!r}")
    if position < MARRIAGE_MINIMUM:
        return SINGLE
    shares[MARRIED] *= rate_factor
    return weighted_choice(make_rng(seed, "marital", index), shares)


def _window(entries, target):
    """The entries (sorted (position, index) pairs) within WINDOW of the target."""
    low = bisect.bisect_left(entries, (target - WINDOW, -1))
    high = bisect.bisect_right(entries, (target + WINDOW, math.inf))
    return entries[low:high]


def _closeness(position, target):
    """1 at the target age, falling in a bell curve with AGE_SPREAD."""
    return math.exp(-0.5 * ((position - target) / AGE_SPREAD) ** 2)


def match_couples(seed, men, women, mixed_weight):
    """Pair men with women. Returns a list of (man index, woman index).

    men, women:   lists of (index, race, position), who are looking for a partner.
    mixed_weight: how much a candidate of another race counts (0 to 1).

    The men go in a shuffled order. Each meets up to CANDIDATES women of his
    own race and up to CANDIDATES of other races whose age fits (within WINDOW
    of the age a wife would typically have), and picks one by closeness of age
    (own race counts fully, others by mixed_weight) or stays single.
    """
    rng = make_rng(seed, "marriage")

    race_of = {index: race for index, race, _ in women}
    position_of = {index: position for index, _, position in women}
    everyone = sorted((position, index) for index, _, position in women)
    by_race = {}
    for index, race, position in women:
        by_race.setdefault(race, []).append((position, index))
    for entries in by_race.values():
        entries.sort()

    # Sorted first, then shuffled: the same result whatever the order of the input.
    order = sorted(men)
    rng.shuffle(order)

    couples = []
    for man_index, man_race, man_position in order:
        target = man_position - EXPECTED_GAP

        same = _window(by_race.get(man_race, []), target)
        if len(same) > CANDIDATES:
            same = rng.sample(same, CANDIDATES)

        # Women of other races: random draws from everyone in the age window,
        # skipping women of his own race, so rare races stay rare.
        others = []
        if mixed_weight > 0:
            pool = _window(everyone, target)
            for _ in range(3 * CANDIDATES):
                if not pool or len(others) == CANDIDATES:
                    break
                entry = pool[rng.randrange(len(pool))]
                if race_of[entry[1]] != man_race and entry not in others:
                    others.append(entry)

        weights = {NO_PARTNER: NO_PARTNER_WEIGHT}
        for position, index in same:
            weights[index] = _closeness(position, target)
        for position, index in others:
            weights[index] = _closeness(position, target) * mixed_weight

        chosen = weighted_choice(rng, weights)
        if chosen is NO_PARTNER:
            continue

        # The woman is taken: remove her from both lists.
        entry = (position_of[chosen], chosen)
        for entries in (everyone, by_race[race_of[chosen]]):
            del entries[bisect.bisect_left(entries, entry)]
        couples.append((man_index, chosen))

    return couples


def assign_marriages(seed, people, mixed_weight):
    """The marital status and spouse of everybody.

    people: list of (index, sex, age_group, race, position).
    Returns a dict of index -> (status, spouse index or None). People who
    aimed to be married but found nobody are single (adults) or widowed
    (older people).
    """
    rate = marriage_rate_factor(seed)
    intended = {
        index: intended_status(seed, index, group, position, rate)
        for index, sex, group, race, position in people
    }

    men = [
        (index, race, position)
        for index, sex, group, race, position in people
        if intended[index] == MARRIED and sex == MALE
    ]
    women = [
        (index, race, position)
        for index, sex, group, race, position in people
        if intended[index] == MARRIED and sex == FEMALE
    ]

    result = {}
    for index, sex, group, race, position in people:
        status = intended[index]
        if status == MARRIED:
            # Provisional: replaced below for everybody who finds a partner.
            status = SINGLE if group == ADULT else WIDOWED
        result[index] = (status, None)

    for man, woman in match_couples(seed, men, women, mixed_weight):
        result[man] = (MARRIED, woman)
        result[woman] = (MARRIED, man)
    return result
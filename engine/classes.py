"""Class and level of the people of a settlement. Pure Python, no Django.

The highest level of each class follows the DMG (dice per class in
classes.json, community modifiers below). PROVISIONAL numbers (my
assumptions): the career numbers below, the level ratios in classes.json and
the class affinities in races.json. Change them there.
"""
import math
import re

from .noise import NOISE, jitter
from .quotas import seeded_quotas
from .rng import make_rng, weighted_choice

# The DMG's highest-level locals: each class rolls its own dice (stored on the
# class, e.g. "1d8" for fighters, "4d4" for commoners) plus this modifier for
# the community size (names from engine/demographics.py). A result of 0 or
# less means the settlement has no member of that class.
COMMUNITY_MODIFIERS = {
    "Thorp": -3,
    "Hamlet": -2,
    "Village": -1,
    "Small town": 0,
    "Large town": 3,
    "Small city": 6,
    "Large city": 9,
    "Metropolis": 12,
}

# No levels above 20: epic levels are not part of this generator.
MAX_LEVEL = 20

_DICE = re.compile(r"^([1-9]\d?)d([1-9]\d?)$")

# The level ratio of a class stays within these limits (as on the model).
MIN_LEVEL_RATIO = 0.05
MAX_LEVEL_RATIO = 0.9

# Career score = sqrt(relative age) + noise, plus a bonus for prodigies and a
# penalty for people who never had the drive or the chance to progress.
CAREER_NOISE = 0.15
PRODIGY_SHARE = 0.03
PRODIGY_BONUS = 0.5
STALLED_SHARE = 0.12
STALLED_PENALTY = 0.4


def parse_dice(text):
    """ "3d4" -> (3, 4). Raises ValueError for anything else."""
    match = _DICE.match(text or "")
    if not match:
        raise ValueError(f"Dice must look like 1d8 or 4d4, not {text!r}.")
    return int(match.group(1)), int(match.group(2))


def highest_level(seed, slug, dice, size_name):
    """The level of the highest-level member of a class in this settlement
    (DMG: the class's dice plus the community modifier, at most MAX_LEVEL).

    0 or less means the class has no members here. Repeatable per seed and class.
    """
    try:
        modifier = COMMUNITY_MODIFIERS[size_name]
    except KeyError:
        raise ValueError(f"Unknown community size: {size_name!r}")
    count, sides = parse_dice(dice)
    rng = make_rng(seed, "highest-level", slug)
    roll = sum(rng.randint(1, sides) for _ in range(count))
    return min(MAX_LEVEL, roll + modifier)


def level_weights(ratio, cap):
    """Weight of every level from 1 to cap: each level is `ratio` times as likely
    as the one below. A ratio of 0.5 is the halving rule."""
    if not 0 < ratio < 1:
        raise ValueError("The level ratio must be above 0 and below 1.")
    if cap < 1:
        raise ValueError("The level cap must be at least 1.")
    return {level: ratio ** (level - 1) for level in range(1, cap + 1)}


def apply_class_affinity(weights, affinity):
    """Multiply the weight of each class named in `affinity` (slug -> multiplier).

    Classes not named keep their weight, and a weight of 0 stays 0.
    """
    return {slug: weight * affinity.get(slug, 1.0) for slug, weight in weights.items()}


def validate_class_affinity(affinity):
    """Raise ValueError with a readable message if the affinity is unusable."""
    if not isinstance(affinity, dict):
        raise ValueError("Class affinity must be a dictionary of class slug -> multiplier.")
    for slug, multiplier in affinity.items():
        if not isinstance(slug, str) or not slug:
            raise ValueError("Class affinity keys must be class slugs.")
        if isinstance(multiplier, bool) or not isinstance(multiplier, (int, float)) or multiplier <= 0:
            raise ValueError(f"{slug}: the multiplier must be a number above 0.")


def class_expectations(race_sizes, weights, affinities):
    """The expected number of people of each class in the whole settlement.

    race_sizes: dict of race slug -> number of people of that race.
    weights:    dict of class slug -> weight of the settlement.
    affinities: dict of race slug -> class affinity of that race.
    Each race splits its people by the weights times its own affinity.
    """
    expected = {slug: 0.0 for slug in weights}
    for race, size in race_sizes.items():
        race_weights = apply_class_affinity(weights, affinities.get(race, {}))
        total = sum(race_weights.values())
        if size == 0 or total <= 0:
            continue
        for slug, weight in race_weights.items():
            expected[slug] += size * weight / total
    return expected


def assign_classes(seed, people, quotas, affinities):
    """Give every person a class so that each class gets exactly its quota.

    people:     list of (index, race slug).
    quotas:     dict of class slug -> number of people; adds up to len(people).
    affinities: dict of race slug -> class affinity.
    Returns a dict of index -> class slug. Each person draws from the places
    still open, weighted by their race's affinity.
    """
    remaining = {slug: count for slug, count in quotas.items() if count > 0}
    if sum(remaining.values()) != len(people):
        raise ValueError("The quotas must add up to the number of people.")

    result = {}
    for index, race in people:
        affinity = affinities.get(race, {})
        weights = {
            slug: count * affinity.get(slug, 1.0)
            for slug, count in remaining.items()
            if count > 0
        }
        slug = weighted_choice(make_rng(seed, "class", index), weights)
        result[index] = slug
        remaining[slug] -= 1
    return result


def level_counts(seed, slug, ratio, cap, size):
    """How many of the `size` people of a class have each level 1..cap.

    The level ratio is varied a little per class and settlement. The counts add
    up to `size`; a rare high level can appear by seeded chance.
    """
    factor = jitter(seed, "level-ratio", slug, NOISE["level_ratio"])
    ratio = min(MAX_LEVEL_RATIO, max(MIN_LEVEL_RATIO, ratio * factor))

    weights = level_weights(ratio, cap)
    total = sum(weights.values())
    expected = {level: size * weight / total for level, weight in weights.items()}
    return seeded_quotas(seed, ("levels", slug), expected, size)


def relative_age(age, adulthood, venerable):
    """How far a person is through their race's adult life: 0 at adulthood,
    1 at the venerable age and beyond."""
    if venerable <= adulthood:
        raise ValueError("The venerable age must be above the adulthood age.")
    return min(1.0, max(0.0, (age - adulthood) / (venerable - adulthood)))


def career_score(seed, index, relative_age_value):
    """A score that decides who gets the higher levels of their class.

    Roughly the square root of the relative age (the XP needed for level n
    grows with n squared, so level grows with the square root of experience),
    plus noise, plus the rare prodigy or stalled career.
    The order of the draws below must not change.
    """
    rng = make_rng(seed, "career", index)
    score = math.sqrt(relative_age_value) + rng.gauss(0, CAREER_NOISE)
    roll = rng.random()
    if roll < PRODIGY_SHARE:
        score += PRODIGY_BONUS
    elif roll < PRODIGY_SHARE + STALLED_SHARE:
        score -= STALLED_PENALTY
    return score


def match_levels(scores, counts):
    """Hand out the levels to people: the lowest scores get the lowest levels.

    scores: dict of person key -> career score.
    counts: dict of level -> number of people with that level; adds up to the
            number of people. Returns a dict of person key -> level.
    """
    levels = [level for level in sorted(counts) for _ in range(counts[level])]
    if len(levels) != len(scores):
        raise ValueError("The level counts must add up to the number of people.")
    order = sorted(scores, key=lambda key: (scores[key], key))
    return dict(zip(order, levels))
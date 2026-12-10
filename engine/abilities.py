"""Ability scores of the people of a settlement. Pure Python, no Django.

PROVISIONAL (from my memory of the DMG and PHB: please check them): the two
arrays, the aging table, the level increases and the shuffling of the order.
"""
from .people import ADULT, MIDDLE, OLD, VENERABLE
from .rng import make_rng

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
PHYSICAL = ("str", "dex", "con")

# The DMG arrays: for NPC classes, and for PC and prestige classes.
NPC_ARRAY = (13, 12, 11, 10, 9, 8)
ELITE_ARRAY = (15, 14, 13, 12, 10, 8)

# The generation methods. The values must match AbilityMethod in accounts/models.py.
NPC_ARRAY_METHOD = "npc_array"
ROLL_3D6 = "3d6"
ROLL_4D6 = "4d6"
METHODS = (NPC_ARRAY_METHOD, ROLL_3D6, ROLL_4D6)

# How much each person's order of abilities is shuffled: a class's most
# important ability is usually, but not always, the person's best.
ORDER_NOISE = 1.0

# The cumulative effects of age, as (physical, mental) change (PHB aging table).
AGE_EFFECTS = {ADULT: (0, 0), MIDDLE: (-1, 1), OLD: (-3, 2), VENERABLE: (-6, 3)}

# +1 to an ability every this many levels, given in turn to the top abilities.
LEVEL_INCREASE_EVERY = 4
INCREASE_ABILITIES = 2


def modifier(score):
    """The ability modifier of a score: 10-11 is 0, 12-13 is +1, 8-9 is -1."""
    return (score - 10) // 2


def validate_priority(priority):
    """Raise ValueError unless the priority lists all six abilities exactly once."""
    if (
        not isinstance(priority, list)
        or len(priority) != len(ABILITIES)
        or not all(isinstance(ability, str) for ability in priority)
        or set(priority) != set(ABILITIES)
    ):
        raise ValueError(
            f"The priority must list each of {', '.join(ABILITIES)} exactly once."
        )


def age_modifiers(age_group):
    """The change of each ability caused by age: a dict of ability -> change."""
    try:
        physical, mental = AGE_EFFECTS[age_group]
    except KeyError:
        raise ValueError(f"Unknown age group: {age_group!r}")
    return {ability: physical if ability in PHYSICAL else mental for ability in ABILITIES}


def base_scores(method, rng, class_type):
    """Six scores, best first, before race, age and level.

    class_type: "npc", "pc" or "prestige" (the values of ClassType in
    rules/models.py); it only matters for the array method.
    """
    if method == NPC_ARRAY_METHOD:
        return list(NPC_ARRAY if class_type == "npc" else ELITE_ARRAY)
    if method == ROLL_3D6:
        scores = [sum(rng.randint(1, 6) for _ in range(3)) for _ in range(6)]
    elif method == ROLL_4D6:
        scores = []
        for _ in range(6):
            dice = sorted(rng.randint(1, 6) for _ in range(4))
            scores.append(sum(dice[1:]))  # the lowest die is dropped
    else:
        raise ValueError(f"Unknown ability method: {method!r}")
    return sorted(scores, reverse=True)


def ability_order(rng, priority):
    """This person's abilities, most important first.

    Each ability's rank in the class priority is shuffled a little, so the
    order varies between people. One random draw per ability, in the order
    of the priority; this order must not change.
    """
    ranked = {
        ability: rank + rng.gauss(0, ORDER_NOISE) for rank, ability in enumerate(priority)
    }
    return sorted(priority, key=lambda ability: ranked[ability])


def person_abilities(seed, index, method, class_type, priority, racial, age_group, level):
    """The six final ability scores of one person: a dict of ability -> score.

    priority: the class's abilities, most important first (empty = default order).
    racial:   dict of ability -> racial modifier (missing abilities count as 0).
    The order of the random draws below must not change, or existing seeds
    would give different people.
    """
    rng = make_rng(seed, "abilities", index)
    order = ability_order(rng, priority or list(ABILITIES))
    scores = dict(zip(order, base_scores(method, rng, class_type)))

    aging = age_modifiers(age_group)
    for ability in ABILITIES:
        scores[ability] += racial.get(ability, 0) + aging[ability]

    for step in range(level // LEVEL_INCREASE_EVERY):
        scores[order[step % INCREASE_ABILITIES]] += 1

    return {ability: max(1, score) for ability, score in scores.items()}
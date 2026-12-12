"""Hit points and the size modifier. Pure Python, no Django.

Armor class, saves, attacks and the rest of the character sheet are in
engine/character_sheet.py.
"""
from .rng import make_rng

# The modifier to AC and attack rolls for each size. The keys must match
# Size in rules/models.py.
SIZE_MODIFIER = {
    "fine": 8,
    "diminutive": 4,
    "tiny": 2,
    "small": 1,
    "medium": 0,
    "large": -1,
    "huge": -2,
    "gargantuan": -4,
    "colossal": -8,
}


def roll_hit_points(seed, index, hit_die, level, con_modifier):
    """The hit points of one person.

    hit_die: one die for every level, or a list with the die of each level
    (a multiclass character: engine/multiclass.hit_dice).
    The first level is the full hit die; every further level is rolled.
    The Constitution modifier is added every level, and a level never gives
    less than 1 hit point. The order of the draws below must not change.
    """
    rng = make_rng(seed, "hp", index)
    dice = hit_die if isinstance(hit_die, (list, tuple)) else [hit_die] * level
    total = 0
    for current in range(1, level + 1):
        die = dice[current - 1]
        roll = die if current == 1 else rng.randint(1, die)
        total += max(1, roll + con_modifier)
    return total

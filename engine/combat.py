"""Hit points, saves, attack bonuses, initiative and armor class. Pure Python, no Django.

PROVISIONAL: the size table is from my memory of the SRD; please check it.
Not included yet: situational bonuses (they are shown next to the numbers
later), armor and shields, touch and flat-footed AC, the Hide size modifier.
"""
from .abilities import ABILITIES, modifier
from .effects import total_bonus
from .progression import base_attack_bonus, base_save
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

    The first level is the full hit die; every further level is rolled.
    The Constitution modifier is added every level, and a level never gives
    less than 1 hit point. The order of the draws below must not change.
    """
    rng = make_rng(seed, "hp", index)
    total = 0
    for current in range(1, level + 1):
        roll = hit_die if current == 1 else rng.randint(1, hit_die)
        total += max(1, roll + con_modifier)
    return total


def derived_stats(level, bab_progression, save_progressions, scores, size, effects):
    """The numbers that follow from class, abilities, size and racial effects.

    save_progressions: (fort, ref, will) progressions of the class.
    scores:            dict of ability -> final score.
    size:              the race's size, a key of SIZE_MODIFIER.
    effects:           the effects that apply (engine/effects.py); only those
                       without a condition are counted.
    """
    mods = {ability: modifier(scores[ability]) for ability in ABILITIES}
    size_mod = SIZE_MODIFIER[size]
    fort, ref, will = save_progressions

    bab = base_attack_bonus(level, bab_progression)
    attack = total_bonus(effects, "attack")

    return {
        "bab": bab,
        "melee": bab + mods["str"] + size_mod + attack,
        "ranged": bab + mods["dex"] + size_mod + attack,
        "fort": base_save(level, fort) + mods["con"] + total_bonus(effects, "save.fort"),
        "ref": base_save(level, ref) + mods["dex"] + total_bonus(effects, "save.ref"),
        "will": base_save(level, will) + mods["wis"] + total_bonus(effects, "save.will"),
        "ac": 10 + mods["dex"] + size_mod + total_bonus(effects, "ac"),
        "initiative": mods["dex"] + total_bonus(effects, "initiative"),
    }
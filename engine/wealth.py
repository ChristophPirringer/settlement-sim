"""What each person owns: the value of their gear and goods, in gold pieces.

The base is the NPC gear value by level of the 3.5 Dungeon Master's Guide
(Table 4-23, NPC Gear Value; not part of the SRD). That table is written for
NPCs with PC classes, who adventure. Everyone else gets a share of it: each
class has a wealth factor (rules data, CharacterClass.wealth_factor), e.g.
a commoner 0.1, so a 1st-level farmer owns about 90 gp of tools, clothes and
household goods. Business owners have more (OWNER_FACTOR), and every person
varies around the expected value (NOISE_SIGMA).

Later steps spend this on equipment (rules.Item); for now it is the number.
"""
import math

# DMG Table 4-23: NPC Gear Value, in gp, by character level.
NPC_GEAR_VALUE = {
    1: 900, 2: 2000, 3: 2500, 4: 3300, 5: 4300, 6: 5600, 7: 7200, 8: 9400,
    9: 12000, 10: 16000, 11: 21000, 12: 27000, 13: 35000, 14: 45000, 15: 59000,
    16: 77000, 17: 100000, 18: 130000, 19: 170000, 20: 220000,
}
# Owning a business: its stock, tools and savings.
OWNER_FACTOR = 1.5
# Personal variation: a factor of exp(gauss(0, NOISE_SIGMA)); 0.35 keeps
# two thirds of people within about -30% and +40% of the expected value.
NOISE_SIGMA = 0.35


def gear_value(level):
    """The DMG gear value for a level; past 20th it keeps growing as from 19th to 20th."""
    if level < 1:
        return 0
    if level <= 20:
        return NPC_GEAR_VALUE[level]
    return round(NPC_GEAR_VALUE[20] * (NPC_GEAR_VALUE[20] / NPC_GEAR_VALUE[19]) ** (level - 20))


def expected_wealth(level, class_factor, owner=False):
    """The expected wealth in gp, without personal variation."""
    return gear_value(level) * class_factor * (OWNER_FACTOR if owner else 1)


def roll_wealth(rng, level, class_factor, owner=False):
    """A person's wealth in whole gp (at least 1 for anyone with a level)."""
    value = expected_wealth(level, class_factor, owner) * math.exp(rng.gauss(0, NOISE_SIGMA))
    if value <= 0:
        return 0
    # Round to what matters: whole gp under 100, then 2 significant digits.
    if value >= 100:
        digits = int(math.floor(math.log10(value))) - 1
        value = round(value, -digits)
    return max(1, int(round(value)))


def format_cp(cp):
    """An amount in copper pieces as coins: 1505 -> "15 gp 5 cp", 0 -> "0 gp";
    a negative amount (overspent) gets a minus sign."""
    sign = "-" if cp < 0 else ""
    gp, rest = divmod(abs(int(cp)), 100)
    sp, copper = divmod(rest, 10)
    parts = [f"{gp:,} gp" if gp else "", f"{sp} sp" if sp else "", f"{copper} cp" if copper else ""]
    return sign + (" ".join(part for part in parts if part) or "0 gp")

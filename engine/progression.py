"""D&D 3.5 class progressions: attack bonus and saving throws by level.

Pure Python: no Django, no database. The values below are plain strings
that must match the choices on the CharacterClass model (a test enforces it).
"""

# Base attack bonus (BAB) progressions.
BAB_FULL = "full"      # Fighter, Barbarian, Paladin, Ranger, Warrior
BAB_MEDIUM = "medium"  # Cleric, Rogue, Bard, Monk, Druid, Expert, Aristocrat
BAB_POOR = "poor"      # Wizard, Sorcerer, Commoner, Adept

# Saving throw progressions.
SAVE_GOOD = "good"
SAVE_POOR = "poor"


def base_attack_bonus(level, progression):
    """Base attack bonus of a class at the given level (1 or higher)."""
    _check_level(level)
    if progression == BAB_FULL:
        return level
    if progression == BAB_MEDIUM:
        return level * 3 // 4  # "//" divides and rounds down
    if progression == BAB_POOR:
        return level // 2
    raise ValueError(f"Unknown attack bonus progression: {progression!r}")


def base_save(level, progression):
    """Base saving throw bonus at the given level (1 or higher)."""
    _check_level(level)
    if progression == SAVE_GOOD:
        return 2 + level // 2
    if progression == SAVE_POOR:
        return level // 3
    raise ValueError(f"Unknown save progression: {progression!r}")


def _check_level(level):
    # Fail loudly on nonsense input instead of returning a wrong number.
    if level < 1:
        raise ValueError("Level must be 1 or higher.")
"""The D&D 3.5 skills, for checking data. Pure Python, no Django.

Craft and Profession take any subject: "Craft (pottery)", "Profession (miller)".
Knowledge and Perform take one of a fixed list of subjects.
"""
import re

from .abilities import ABILITIES

SKILLS = {
    "Appraise", "Balance", "Bluff", "Climb", "Concentration", "Decipher Script",
    "Diplomacy", "Disable Device", "Disguise", "Escape Artist", "Forgery",
    "Gather Information", "Handle Animal", "Heal", "Hide", "Intimidate", "Jump",
    "Listen", "Move Silently", "Open Lock", "Ride", "Search", "Sense Motive",
    "Sleight of Hand", "Speak Language", "Spellcraft", "Spot", "Survival", "Swim",
    "Tumble", "Use Magic Device", "Use Rope",
}

# Skills that need a subject in brackets, and the allowed subjects (None: any).
SUBJECT_SKILLS = {
    "Craft": None,
    "Profession": None,
    "Knowledge": {
        "arcana", "architecture and engineering", "dungeoneering", "geography",
        "history", "local", "nature", "nobility and royalty", "religion", "the planes",
    },
    "Perform": {
        "act", "comedy", "dance", "keyboard instruments", "oratory",
        "percussion instruments", "string instruments", "wind instruments", "sing",
    },
}

_WITH_SUBJECT = re.compile(r"^(\w+) \(([a-z' -]+)\)$")


def validate_skill(name):
    """Raise ValueError unless name is a 3.5 skill, e.g. "Appraise" or "Craft (pottery)"."""
    if name in SKILLS:
        return
    match = _WITH_SUBJECT.match(name)
    if match and match.group(1) in SUBJECT_SKILLS:
        allowed = SUBJECT_SKILLS[match.group(1)]
        if allowed is None or match.group(2) in allowed:
            return
    raise ValueError(f"Not a D&D 3.5 skill: {name!r}")


def validate_profession_data(abilities, skills):
    """Check a profession's key abilities and skills. Raises ValueError."""
    if not isinstance(abilities, list) or not isinstance(skills, list):
        raise ValueError("Abilities and skills must be lists.")
    for ability in abilities:
        if ability not in ABILITIES:
            raise ValueError(f"Unknown ability: {ability!r}")
    if len(set(abilities)) != len(abilities):
        raise ValueError("An ability is listed twice.")
    for skill in skills:
        validate_skill(skill)
    if len(set(skills)) != len(skills):
        raise ValueError("A skill is listed twice.")

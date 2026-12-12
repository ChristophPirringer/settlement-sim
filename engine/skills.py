"""The D&D 3.5 skills: checking data, and the skill ranks of people. Pure Python, no Django.

Craft and Profession take any subject: "Craft (pottery)", "Profession (miller)".
Knowledge and Perform take one of a fixed list of subjects.
"""
import math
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


def validate_class_skills(skills):
    """Check a class skill list. A subject skill may stand without a subject
    ("Craft", "Knowledge"), meaning every subject. Raises ValueError."""
    if not isinstance(skills, list):
        raise ValueError("Class skills must be a list.")
    for skill in skills:
        if skill not in SUBJECT_SKILLS:
            validate_skill(skill)
    if len(set(skills)) != len(skills):
        raise ValueError("A skill is listed twice.")


# --- Skill ranks of generated people ---------------------------------------
#
# PROVISIONAL numbers (my assumptions): change them here.

# The key ability of each skill (Speak Language has none: it buys languages,
# and generated people do not buy it).
SKILL_ABILITIES = {
    "Appraise": "int", "Balance": "dex", "Bluff": "cha", "Climb": "str",
    "Concentration": "con", "Craft": "int", "Decipher Script": "int",
    "Diplomacy": "cha", "Disable Device": "int", "Disguise": "cha",
    "Escape Artist": "dex", "Forgery": "int", "Gather Information": "cha",
    "Handle Animal": "cha", "Heal": "wis", "Hide": "dex", "Intimidate": "cha",
    "Jump": "str", "Knowledge": "int", "Listen": "wis", "Move Silently": "dex",
    "Open Lock": "dex", "Perform": "cha", "Profession": "wis", "Ride": "dex",
    "Search": "int", "Sense Motive": "wis", "Sleight of Hand": "dex",
    "Spellcraft": "int", "Spot": "wis", "Survival": "wis", "Swim": "str",
    "Tumble": "dex", "Use Magic Device": "cha", "Use Rope": "dex",
}

# Subjects a person may take up out of interest (besides their profession's).
CRAFT_SUBJECTS = (
    "carpentry", "pottery", "leatherworking", "weaving", "woodworking",
    "basketweaving", "cooking", "painting", "sculpting", "calligraphy",
)

# How strongly a skill draws skill points. Every point is a weighted draw:
# the profession's skills first (the first listed most), then the person's
# own interests, then other class skills; cross-class skills rarely.
PROFESSION_WEIGHT = 12
FIRST_PROFESSION_BONUS = 1.5
INTEREST_WEIGHT = 4
CLASS_SKILL_WEIGHT = 1
CROSS_CLASS_WEIGHT = 0.15
# Each person has this many interests: skills they like, whatever their job.
INTERESTS = 2
# Personal noise on every weight: a factor of exp(gauss(0, NOISE_SIGMA)).
NOISE_SIGMA = 0.5
# Each point of the key ability's modifier multiplies the weight by this.
ABILITY_PULL = 1.2


def base_skill(name):
    """"Craft (pottery)" -> "Craft"; "Spot" -> "Spot"."""
    match = _WITH_SUBJECT.match(name)
    return match.group(1) if match else name


def is_class_skill(name, class_skills):
    """Whether a skill is a class skill: listed as it is, or as a bare subject skill."""
    return name in class_skills or base_skill(name) in SUBJECT_SKILLS and base_skill(name) in class_skills


def skill_points_by_level(class_points, int_modifier, level, bonus=0):
    """Skill points gained at each level (3.5): (class + Int, at least 1) per
    level, four times at first level; a racial bonus (human: 1) is added the
    same way."""
    if level < 1:
        raise ValueError("Level must be at least 1.")
    per_level = max(1, class_points + int_modifier) + bonus
    return [per_level * 4] + [per_level] * (level - 1)


def _candidates(rng, profession_skills):
    """Every skill this person could put points into, sorted."""
    skills = {name for name in SKILLS if name != "Speak Language"}
    skills |= set(profession_skills)
    skills.add(f"Knowledge ({rng.choice(sorted(SUBJECT_SKILLS['Knowledge']))})")
    skills.add(f"Perform ({rng.choice(sorted(SUBJECT_SKILLS['Perform']))})")
    skills.add(f"Craft ({rng.choice(CRAFT_SUBJECTS)})")
    return sorted(skills)


def allocate_skills(rng, points_by_level, class_skills, profession_skills=(),
                    ability_modifiers=None, free_class_skills=0, second=None, required=None):
    """Spend a person's skill points. Returns {skill name: ranks}.

    rng:               the person's own random stream.
    points_by_level:   skill points gained at each level (skill_points_by_level).
    class_skills:      the class's class skills (bare subject skills cover all subjects).
    profession_skills: the profession's skills, most important first.
    ability_modifiers: {"str": 1, ...}; a good key ability draws more points.
    free_class_skills: classes that pick class skills (the expert) take the
                       profession's skills, the interests and then the skills
                       they like best, up to this number.

    second:            a skill kept at half its cap or more (at least one
                       rank) right after the main skill: a guildmaster's
                       guild skill (engine/guilds.py).

    required:          ranks a planned prestige class needs:
                       {skill: (ranks, by)}; raised before anything else at
                       every level before `by` (engine/class_paths.py).

    The profession's main skill (the first listed) is raised to its cap
    every level before anything else; the other points are weighted draws.
    3.5 rules: a class skill costs 1 point per rank, up to level + 3 ranks; a
    cross-class skill 1 point per half rank, up to half that. Points that
    nothing can take any more are lost. Ranks are whole or half numbers.
    """
    modifiers = ability_modifiers or {}
    candidates = _candidates(rng, profession_skills)
    if required:
        candidates = sorted(set(candidates) | set(required))
    noise = {name: math.exp(rng.gauss(0, NOISE_SIGMA)) for name in candidates}

    def pull(name):
        ability = SKILL_ABILITIES.get(base_skill(name))
        modifier = max(-3, min(5, modifiers.get(ability, 0)))
        return noise[name] * ABILITY_PULL ** modifier

    # Interests: skills outside the job that this person likes.
    others = [name for name in candidates if name not in profession_skills]
    interests = []
    for _ in range(min(INTERESTS, len(others))):
        weights = [pull(name) for name in others]
        pick = rng.choices(others, weights)[0]
        interests.append(pick)
        others.remove(pick)

    chosen = set(class_skills)
    if free_class_skills:
        picks = list(dict.fromkeys([*profession_skills, *interests]))
        rest = sorted(others, key=lambda name: (-pull(name), name))
        chosen |= set((picks + rest)[:free_class_skills])
    in_class = {name: is_class_skill(name, chosen) for name in candidates}

    weight = {}
    for name in candidates:
        if name in profession_skills:
            base = PROFESSION_WEIGHT
            if name == profession_skills[0]:
                base *= FIRST_PROFESSION_BONUS
        elif name in interests:
            base = INTEREST_WEIGHT
        elif in_class[name]:
            base = CLASS_SKILL_WEIGHT
        else:
            base = CROSS_CLASS_WEIGHT
        weight[name] = base * pull(name)

    halves = dict.fromkeys(candidates, 0)  # ranks in half ranks
    for level, points in enumerate(points_by_level, start=1):
        cap = {name: (level + 3) * (2 if in_class[name] else 1) for name in candidates}
        step = {name: 2 if in_class[name] else 1 for name in candidates}
        for name, (ranks, by) in (required or {}).items():
            while (points and level < by and halves[name] < ranks * 2
                   and halves[name] + step[name] <= cap[name]):
                halves[name] += step[name]
                points -= 1
        # The profession's main skill comes first: raised to its cap each level.
        if profession_skills:
            focus = profession_skills[0]
            while points and halves[focus] + step[focus] <= cap[focus]:
                halves[focus] += step[focus]
                points -= 1
        if second in halves:
            target = max(2, cap[second] // 2)
            while points and halves[second] < target and halves[second] + step[second] <= cap[second]:
                halves[second] += step[second]
                points -= 1
        open_skills = [name for name in candidates if halves[name] + step[name] <= cap[name]]
        for _ in range(points):
            if not open_skills:
                break
            name = rng.choices(open_skills, [weight[n] for n in open_skills])[0]
            halves[name] += step[name]
            if halves[name] + step[name] > cap[name]:
                open_skills.remove(name)

    return {
        name: halves[name] // 2 if halves[name] % 2 == 0 else halves[name] / 2
        for name in candidates if halves[name]
    }

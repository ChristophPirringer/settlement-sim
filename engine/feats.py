"""Feats of generated people. Pure Python, no Django.

3.5 rules: one feat at 1st level and at every third character level (3rd,
6th, ...); humans one more at 1st level (their "bonus_feats" effect). Classes
add bonus feats (fighter, wizard, monk) and grant some feats outright (Track,
Scribe Scroll, ...): see the class's feat_grants in classes.json. A feat is
only taken when its prerequisites are met at that level; class bonus feats
that the SRD grants regardless of prerequisites (monk, ranger) skip the check.

Which feat a person takes is a weighted draw: the class's favourite feats
(CLASS_FEATS), the profession's category (CATEGORY_FEATS), a little for any
other feat they qualify for, and personal noise.

PROVISIONAL weights (my assumptions): change them here.
"""
import math
import re

from .effects import total_bonus
from .skills import base_skill

# Weight of every feat that is neither a class nor a category favourite.
OTHER_FEAT_WEIGHT = 0.15
# Personal noise on each feat's weight: exp(gauss(0, this)).
FEAT_NOISE = 0.6

MARTIAL = {
    "power-attack": 4, "weapon-focus": 4, "improved-initiative": 3, "cleave": 3,
    "toughness": 2, "dodge": 2, "combat-reflexes": 2, "weapon-specialization": 4,
    "iron-will": 1, "great-fortitude": 1, "endurance": 1, "blind-fight": 1,
    "point-blank-shot": 1, "precise-shot": 1, "improved-critical": 2,
    "mounted-combat": 1, "two-weapon-fighting": 1, "alertness": 1, "great-cleave": 1,
    "improved-sunder": 1, "improved-bull-rush": 1, "greater-weapon-focus": 2,
    "greater-weapon-specialization": 2, "quick-draw": 1, "lightning-reflexes": 1,
}
CASTER = {
    "combat-casting": 2, "spell-focus": 3, "spell-penetration": 2, "iron-will": 1,
    "toughness": 1, "improved-initiative": 1, "brew-potion": 3, "scribe-scroll": 2,
    "craft-wondrous-item": 2, "craft-wand": 2, "craft-magic-arms-and-armor": 1,
    "eschew-materials": 1, "empower-spell": 1, "extend-spell": 2, "silent-spell": 1,
    "still-spell": 1, "quicken-spell": 1, "maximize-spell": 1, "enlarge-spell": 1,
    "greater-spell-focus": 1, "augment-summoning": 1, "alertness": 1,
}
CLASS_FEATS = {
    "commoner": {
        "skill-focus": 5, "toughness": 3, "endurance": 2, "great-fortitude": 2,
        "alertness": 2, "run": 1, "self-sufficient": 1, "athletic": 1, "animal-affinity": 2,
        "diligent": 1, "iron-will": 1, "lightning-reflexes": 1,
    },
    "expert": {
        "skill-focus": 6, "diligent": 2, "negotiator": 2, "investigator": 2, "deft-hands": 2,
        "nimble-fingers": 1, "persuasive": 2, "alertness": 1, "magical-aptitude": 1,
        "self-sufficient": 1, "animal-affinity": 1, "iron-will": 1, "athletic": 0.5,
    },
    "aristocrat": {
        "negotiator": 3, "persuasive": 3, "skill-focus": 2, "investigator": 1, "iron-will": 1,
        "alertness": 1, "weapon-focus": 1, "mounted-combat": 1, "leadership": 1,
        "deceitful": 1, "animal-affinity": 1,
    },
    "warrior": MARTIAL,
    "fighter": MARTIAL,
    "barbarian": {**MARTIAL, "weapon-specialization": 0, "toughness": 3, "endurance": 2,
                  "run": 1, "improved-sunder": 2},
    "paladin": {**MARTIAL, "weapon-specialization": 0, "extra-turning": 1,
                "mounted-combat": 3, "ride-by-attack": 2, "spirited-charge": 1},
    "ranger": {**MARTIAL, "weapon-specialization": 0, "point-blank-shot": 3,
               "self-sufficient": 2, "alertness": 2, "stealthy": 1},
    "monk": {
        "dodge": 3, "mobility": 2, "improved-initiative": 3, "combat-reflexes": 2,
        "weapon-finesse": 2, "power-attack": 1, "toughness": 1, "iron-will": 1,
        "spring-attack": 1, "acrobatic": 1, "agile": 1,
    },
    "rogue": {
        "weapon-finesse": 3, "dodge": 2, "improved-initiative": 3, "stealthy": 2,
        "deceitful": 2, "nimble-fingers": 2, "combat-expertise": 1, "mobility": 1,
        "two-weapon-fighting": 1, "point-blank-shot": 1, "alertness": 1, "agile": 1,
        "acrobatic": 1, "improved-feint": 1, "persuasive": 1,
    },
    "bard": {
        "persuasive": 2, "negotiator": 1, "skill-focus": 2, "combat-casting": 1,
        "dodge": 1, "weapon-finesse": 1, "extend-spell": 1, "improved-initiative": 1,
        "deceitful": 1, "iron-will": 1, "lightning-reflexes": 1,
    },
    # Improved Familiar needs arcane caster levels: adepts never take it.
    "adept": {**CASTER, "craft-wand": 0.5, "quicken-spell": 0.2, "skill-focus": 1,
              "improved-familiar": 0},
    "cleric": {**CASTER, "extra-turning": 3, "improved-turning": 2},
    "druid": {**CASTER, "natural-spell": 3, "self-sufficient": 1, "animal-affinity": 1},
    "sorcerer": {**CASTER, "improved-familiar": 1.5},
    "wizard": {**CASTER, "spell-mastery": 0, "improved-familiar": 1.5},
}
# The profession's category adds these.
CATEGORY_FEATS = {
    "craft": {"skill-focus": 3, "deft-hands": 1, "diligent": 1},
    "trade": {"negotiator": 3, "persuasive": 1, "diligent": 1, "skill-focus": 1},
    "learned": {"skill-focus": 2, "investigator": 2, "diligent": 1},
    "labour": {"toughness": 2, "endurance": 2, "athletic": 1},
    "farming": {"self-sufficient": 1, "endurance": 1, "animal-affinity": 1},
    "service": {"persuasive": 1, "alertness": 1},
    "civic": {"investigator": 1, "negotiator": 1, "persuasive": 1, "alertness": 1},
    "martial": {"alertness": 2, "power-attack": 1, "weapon-focus": 1, "toughness": 1},
    "wilderness": {"self-sufficient": 2, "track": 2, "endurance": 1},
    "animal": {"animal-affinity": 3, "mounted-combat": 1},
    "healing": {"self-sufficient": 2, "skill-focus": 1},
    "religious": {"iron-will": 1, "extra-turning": 1},
    "magical": {"magical-aptitude": 2, "spell-focus": 1},
    "performance": {"skill-focus": 2, "persuasive": 1, "agile": 1},
    "criminal": {"stealthy": 2, "deceitful": 2, "nimble-fingers": 1},
}

# Feats that can be taken more than once (with a different choice, or stacking).
REPEATABLE = {"skill-focus", "weapon-focus", "weapon-specialization", "greater-weapon-focus",
              "greater-weapon-specialization", "improved-critical", "spell-focus",
              "greater-spell-focus", "toughness", "extra-turning", "martial-weapon-proficiency",
              "exotic-weapon-proficiency"}
# Feats that need a choice, and what kind.
CHOICES = {
    "skill-focus": "skill", "weapon-focus": "weapon", "weapon-specialization": "weapon",
    "greater-weapon-focus": "weapon", "greater-weapon-specialization": "weapon",
    "improved-critical": "weapon", "spell-focus": "school", "greater-spell-focus": "school",
    "martial-weapon-proficiency": "weapon", "exotic-weapon-proficiency": "exotic",
}
# Never chosen automatically: they need a game master (or proficiencies the
# generator does not track).
NEVER_CHOSEN = {"exotic-weapon-proficiency", "simple-weapon-proficiency",
                "martial-weapon-proficiency", "armor-proficiency-light",
                "armor-proficiency-medium", "armor-proficiency-heavy",
                "shield-proficiency", "tower-shield-proficiency"}

# Feats only spellcasters take (with metamagic feats): useless without spells,
# even where the SRD names no prerequisite.
CASTER_FEATS = {"spell-focus", "greater-spell-focus", "spell-penetration",
                "greater-spell-penetration", "combat-casting", "eschew-materials",
                "augment-summoning", "improved-counterspell", "spell-mastery"}

# What a feat is for: "combat", "casting", "skill" or "general" (feat_role).
# Feats that are neither a class favourite nor a category favourite get
# OTHER_FEAT_WEIGHT x the class's factor for their role: commoners, experts
# and aristocrats seldom pick combat feats, spellcasters lean to casting feats.
ROLE_FACTORS = {
    "commoner": {"combat": 0.15, "skill": 3, "general": 1.5},
    "expert": {"combat": 0.15, "skill": 3, "general": 1.5},
    "aristocrat": {"combat": 0.4, "skill": 3, "general": 1.5},
    "warrior": {"combat": 3, "skill": 0.5},
    "fighter": {"combat": 3, "skill": 0.5},
    "barbarian": {"combat": 3, "skill": 0.5},
    "paladin": {"combat": 2.5, "casting": 0.5},
    "ranger": {"combat": 2.5, "casting": 0.5},
    "monk": {"combat": 2.5},
    "rogue": {"combat": 1.5, "skill": 2},
    "bard": {"combat": 0.7, "skill": 2, "casting": 2},
    "adept": {"combat": 0.3, "casting": 3},
    "cleric": {"combat": 0.6, "casting": 4},
    "druid": {"combat": 0.4, "casting": 4},
    "sorcerer": {"combat": 0.3, "casting": 4},
    "wizard": {"combat": 0.3, "casting": 4},
}
# Feats that serve casting without being metamagic or item creation.
CASTING_ROLE = {"natural-spell", "extra-turning", "improved-turning", "spell-mastery"}
# Combat feats that are not fighter bonus feats.
COMBAT_ROLE = {"toughness", "diehard"}

SCHOOLS = ("abjuration", "conjuration", "divination", "enchantment", "evocation",
           "illusion", "necromancy", "transmutation")

# The weapons each class tends to favour (Weapon Focus and the like).
CLASS_WEAPONS = {
    "commoner": ["club", "quarterstaff", "light crossbow", "dagger", "sickle", "spear"],
    "expert": ["dagger", "light crossbow", "short sword", "club"],
    "aristocrat": ["longsword", "rapier", "light crossbow"],
    "warrior": ["longsword", "spear", "battleaxe", "heavy mace", "longbow", "halberd"],
    "fighter": ["longsword", "greatsword", "battleaxe", "longbow", "bastard sword", "halberd"],
    "barbarian": ["greataxe", "greatsword", "battleaxe"],
    "paladin": ["longsword", "heavy lance", "heavy mace"],
    "ranger": ["longbow", "longsword", "short sword"],
    "monk": ["unarmed strike", "kama", "quarterstaff"],
    "rogue": ["rapier", "short sword", "shortbow", "dagger"],
    "bard": ["rapier", "longsword", "shortbow"],
}
DEFAULT_WEAPONS = ["dagger", "quarterstaff", "light crossbow"]

# Numeric effects of feats (engine/effects.py). Skill Focus is added per choice.
FEAT_EFFECTS = {
    "acrobatic": [("skill.jump", 2), ("skill.tumble", 2)],
    "agile": [("skill.balance", 2), ("skill.escape-artist", 2)],
    "alertness": [("skill.listen", 2), ("skill.spot", 2)],
    "animal-affinity": [("skill.handle-animal", 2), ("skill.ride", 2)],
    "athletic": [("skill.climb", 2), ("skill.swim", 2)],
    "deceitful": [("skill.disguise", 2), ("skill.forgery", 2)],
    "deft-hands": [("skill.sleight-of-hand", 2), ("skill.use-rope", 2)],
    "diligent": [("skill.appraise", 2), ("skill.decipher-script", 2)],
    "investigator": [("skill.gather-information", 2), ("skill.search", 2)],
    "magical-aptitude": [("skill.spellcraft", 2), ("skill.use-magic-device", 2)],
    "negotiator": [("skill.diplomacy", 2), ("skill.sense-motive", 2)],
    "nimble-fingers": [("skill.disable-device", 2), ("skill.open-lock", 2)],
    "persuasive": [("skill.bluff", 2), ("skill.intimidate", 2)],
    "self-sufficient": [("skill.heal", 2), ("skill.survival", 2)],
    "stealthy": [("skill.hide", 2), ("skill.move-silently", 2)],
    "great-fortitude": [("save.fort", 2)],
    "iron-will": [("save.will", 2)],
    "lightning-reflexes": [("save.ref", 2)],
    "improved-initiative": [("initiative", 4)],
}
TOUGHNESS_HP = 3


def skill_target(name):
    """"Craft (pottery)" -> "skill.craft-pottery"; "Spot" -> "skill.spot"."""
    return "skill." + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def skill_bonus(effects, name):
    """The always-on bonus on one skill from racial and feat effects.

    "Craft (pottery)" also gets the bonuses on Craft as a whole ("skill.craft").
    """
    target = skill_target(name)
    whole = skill_target(base_skill(name))
    relevant = [dict(effect, target=target) for effect in effects
                if effect["target"] in (target, whole)]
    return total_bonus(relevant, target)


def feat_effects(feats):
    """The effects (engine/effects.py) of a person's feats: [{"target", "bonus", "type"}]."""
    effects = []
    for feat in feats:
        slug = feat["slug"]
        for target, bonus in FEAT_EFFECTS.get(slug, ()):
            effects.append({"target": target, "bonus": bonus, "type": "untyped"})
        if slug == "skill-focus" and feat.get("choice"):
            effects.append({"target": skill_target(feat["choice"]), "bonus": 3, "type": "untyped"})
    return effects


def feat_role(slug, feat):
    """"combat", "casting", "skill" or "general" for one feat."""
    if (slug in CASTER_FEATS or slug in CASTING_ROLE
            or {"Metamagic", "Item Creation"} & set(feat.get("types", ()))):
        return "casting"
    if feat.get("fighter_bonus") or slug in COMBAT_ROLE:
        return "combat"
    if slug == "skill-focus" or any(target.startswith("skill.")
                                    for target, _bonus in FEAT_EFFECTS.get(slug, ())):
        return "skill"
    return "general"


def general_feat_levels(level):
    """The character levels (up to `level`) that give a general feat: 1, 3, 6, 9, ..."""
    return [lvl for lvl in range(1, level + 1) if lvl == 1 or lvl % 3 == 0]


class Character:
    """What a feat's prerequisites look at, for one person at one level."""

    def __init__(self, class_slug, level, scores, bab, skills, caster_level, features,
                 class_levels=None):
        self.class_slug = class_slug  # the starting class
        self.level = level  # the character level
        # {class: class level}; a single class by default.
        self.class_levels = class_levels or {class_slug: level}
        self.scores = scores
        self.bab = bab
        self.skills = skills
        self.caster_level = caster_level
        self.features = features
        self.feats = []  # [{"slug", "choice"}]

    def has(self, slug, choice=None):
        return any(f["slug"] == slug and (choice is None or f.get("choice") == choice)
                   for f in self.feats)


def _ranks(character, skill):
    """Ranks in a skill; "Ride" also counts "Ride" only, subject skills match their base."""
    total = 0
    for name, ranks in character.skills.items():
        if name == skill or base_skill(name) == skill:
            total = max(total, ranks)
    return total


def meets(character, prerequisites, choice=None):
    """Whether a character meets a feat's structured prerequisites (choice:
    the weapon, skill or school chosen, for "same_choice" prerequisites)."""
    for need in prerequisites:
        if "ability" in need:
            if character.scores.get(need["ability"], 0) < need["minimum"]:
                return False
        elif "base_attack" in need:
            if character.bab < need["base_attack"]:
                return False
        elif "caster_level" in need:
            if character.caster_level < need["caster_level"]:
                return False
        elif "character_level" in need:
            if character.level < need["character_level"]:
                return False
        elif "class" in need:
            if character.class_levels.get(need["class"], 0) < need["level"]:
                return False
        elif "skill" in need:
            if _ranks(character, need["skill"]) < need["ranks"]:
                return False
        elif "feat" in need:
            wanted = need.get("choice") or (choice if need.get("same_choice") else None)
            if not character.has(need["feat"], wanted):
                return False
        elif "class_feature" in need:
            if need["class_feature"] not in character.features:
                return False
        elif "text" in need:
            return False  # cannot be checked: never chosen automatically
        # "proficiency": the generator does not track proficiencies; assumed met.
    return True


def _choice(rng, kind, slug, character, options):
    """A choice for a feat (weapon, skill, school), or None if none fits."""
    if kind == "skill":
        skills = options.get("skills") or {}
        ranked = sorted(skills.items(), key=lambda item: (-item[1], item[0]))
        candidates = [name for name, ranks in ranked if ranks >= 1
                      and not character.has(slug, name)][:4]
        if not candidates:
            return None
        main = options.get("main_skill")
        if main in candidates and rng.random() < 0.6:
            return main
        return rng.choice(candidates)
    if kind == "weapon":
        if slug in ("weapon-focus", "improved-critical"):
            weapons = list(options.get("weapons") or DEFAULT_WEAPONS)
            fitting = [w for w in weapons if not character.has(slug, w)]
            return rng.choice(fitting) if fitting else None
        # Specialization and the greater feats follow an earlier Weapon Focus.
        earlier = [f["choice"] for f in character.feats if f["slug"] == "weapon-focus"]
        fitting = [w for w in earlier if not character.has(slug, w)]
        return rng.choice(fitting) if fitting else None
    if kind == "school":
        if slug == "greater-spell-focus":
            earlier = [f["choice"] for f in character.feats if f["slug"] == "spell-focus"]
            fitting = [s for s in earlier if not character.has(slug, s)]
            return rng.choice(fitting) if fitting else None
        fitting = [s for s in SCHOOLS if not character.has(slug, s)]
        return rng.choice(fitting)
    return None


def choose_feat(rng, character, feats, pool, weights, options, check=True):
    """Pick one feat from `pool` (slugs) for a character, or None.

    feats:   dict of slug -> {"prerequisites": [...]}.
    weights: dict of slug -> weight (before noise); missing: OTHER_FEAT_WEIGHT.
    options: {"skills": {...}, "main_skill": ..., "weapons": [...]} for choices.
    check:   False for bonus feats the SRD grants regardless of prerequisites.
    """
    candidates = {}
    choices = {}
    for slug in sorted(pool):
        if slug in NEVER_CHOSEN or slug not in feats:
            continue
        if character.has(slug) and slug not in REPEATABLE:
            continue
        if character.caster_level < 1 and (
                slug in CASTER_FEATS or "Metamagic" in feats[slug].get("types", ())):
            continue
        choice = None
        if slug in CHOICES:
            choice = _choice(rng, CHOICES[slug], slug, character, options)
            if choice is None:
                continue
        if check and not meets(character, feats[slug]["prerequisites"], choice):
            continue
        weight = weights.get(slug, OTHER_FEAT_WEIGHT) * math.exp(rng.gauss(0, FEAT_NOISE))
        if weight <= 0:
            continue
        candidates[slug] = weight
        choices[slug] = choice
    if not candidates:
        return None
    keys = sorted(candidates)
    slug = rng.choices(keys, [candidates[k] for k in keys])[0]
    return {"slug": slug, "choice": choices[slug]}


# The weight table and feat pools depend only on the class, the category and
# the feat data; generating a settlement asks for them once per person, so
# they are kept for the same feats dict (checked by identity, so new data is
# never served old tables). Read only: callers must not change them.
_TABLES = {}


def _feat_tables(class_slug, category, feats):
    key = (class_slug, category)
    cached = _TABLES.get(key)
    if cached and cached[0] is feats:
        return cached[1]
    weights = dict(CLASS_FEATS.get(class_slug, {}))
    for slug, weight in CATEGORY_FEATS.get(category, {}).items():
        weights[slug] = weights.get(slug, 0) + weight
    factors = ROLE_FACTORS.get(class_slug, {})
    for slug, feat in feats.items():
        if slug not in weights:
            weights[slug] = OTHER_FEAT_WEIGHT * factors.get(feat_role(slug, feat), 1)
    # Sorted lists: choose_feat sorts its pool, which is quick when it already is.
    general = sorted(feats)
    fighter = sorted(slug for slug, feat in feats.items() if feat.get("fighter_bonus"))
    wizard = sorted(slug for slug, feat in feats.items()
                    if {"Metamagic", "Item Creation"} & set(feat.get("types", ())))
    tables = (weights, general, fighter, wizard)
    if len(_TABLES) > 256:
        _TABLES.clear()
    _TABLES[key] = (feats, tables)
    return tables


def plan_feats(rng, class_slug, level, feats, feat_grants, state_at, options,
               category=None, extra_first_level=0, required=None):
    """All feats of a person, level by level.

    feats:        dict of slug -> {"prerequisites", "fighter_bonus", "types"}.
    feat_grants:  the class's feat_grants (classes.json).
    state_at:     function(level) -> Character at that level (without feats).
    options:      see choose_feat.
    category:     the profession's category (CATEGORY_FEATS), or None.
    extra_first_level: extra general feats at 1st level (humans: 1).
    required:     feats a planned prestige class needs, in the order to take
                  them: [{"slug", "choice", "by"}] (by: the character level
                  they are needed at). Each feat slot before that takes the
                  first of them it can (engine/class_paths.py).
    Returns [{"slug", "choice", "source", "level"}] in the order they were
    gained; level is the character level each one came at. The human's extra
    feat at 1st level has the source "race".
    """
    weights, general, fighter, wizard = _feat_tables(class_slug, category, feats)
    granted = feat_grants.get("granted", {})
    bonus = feat_grants.get("bonus", [])
    styles = feat_grants.get("styles", {})
    style = rng.choice(sorted(styles)) if styles else None
    general_levels = set(general_feat_levels(level))

    taken = []
    pending = [dict(need) for need in required or ()]
    for current in range(1, level + 1):
        character = state_at(current)
        character.feats = [dict(f) for f in taken]

        def planned(pool):
            """The next required feat this slot can take, or None."""
            for need in list(pending):
                slug = need["slug"]
                if current >= need.get("by", level + 1) or slug not in pool or slug not in feats:
                    continue
                if character.has(slug, need.get("choice")) and slug not in REPEATABLE:
                    pending.remove(need)
                    continue
                choice = need.get("choice")
                if choice is None and slug in CHOICES:
                    choice = _choice(rng, CHOICES[slug], slug, character, options)
                if not meets(character, feats[slug]["prerequisites"], choice):
                    continue
                pending.remove(need)
                return {"slug": slug, "choice": choice}
            return None

        def add(feat, source):
            if feat:
                feat = dict(feat, source=source, level=current)
                taken.append(feat)
                character.feats.append(feat)

        for slug in granted.get(str(current), ()):
            if not character.has(slug):
                add({"slug": slug, "choice": None}, "class")
        if style and str(current) in styles[style]:
            add({"slug": styles[style][str(current)], "choice": None}, "combat style")
        for grant in bonus:
            if current not in grant["levels"]:
                continue
            if "options" in grant:
                pool = [slug for slug in grant["options"] if not character.has(slug)]
                add(choose_feat(rng, character, feats, pool, weights, options, check=False),
                    "class bonus")
            elif grant.get("from") == "fighter":
                add((pending and planned(fighter))
                    or choose_feat(rng, character, feats, fighter, weights, options), "fighter bonus")
            elif grant.get("from") == "wizard":
                add((pending and planned(wizard))
                    or choose_feat(rng, character, feats, wizard, weights, options), "wizard bonus")
        if current in general_levels:
            add((pending and planned(general))
                or choose_feat(rng, character, feats, general, weights, options), "level")
            if current == 1:
                for _ in range(extra_first_level):
                    add((pending and planned(general))
                        or choose_feat(rng, character, feats, general, weights, options), "race")
    return taken

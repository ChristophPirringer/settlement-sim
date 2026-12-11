"""Alignments of generated people. Pure Python, no Django.

An alignment is one of the nine codes LG, NG, CG, LN, N, CN, LE, NE, CE: a
position on the law-chaos axis and on the good-evil axis.

3.5 rules used here:
- classes limit alignment (paladin LG, monk any lawful, barbarian and bard
  any nonlawful, druid any neutral): CharacterClass.allowed_alignments;
- a cleric's alignment is within one step of their deity's: one step away
  on one axis, never on both; true neutral only with a neutral deity;
- a cleric cannot cast spells of an alignment opposed to their own, and
  takes an alignment domain (Good, Evil, Law, Chaos) only if they share it.

Which alignment a person has otherwise is a weighted draw: a settlement-wide
base table, the race's usual alignment, the deity they follow, and noise.

PROVISIONAL weights (my assumptions): change them here.
"""
import math

from .rng import make_rng, weighted_choice

ALIGNMENTS = ("LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE")

# Most ordinary people are neutral or lawful; evil is rarer.
BASE_WEIGHTS = {"LG": 10, "NG": 12, "CG": 8, "LN": 14, "N": 22, "CN": 10,
                "LE": 6, "NE": 6, "CE": 3}
# The race's usual alignment (Race.alignment_tendency): the same alignment,
# and one step from it.
RACE_SAME = 4.0
RACE_NEAR = 2.0
# The deity a person follows: the same alignment, one step from it, and an
# opposed alignment on either axis.
DEITY_SAME = 4.0
DEITY_NEAR = 2.0
DEITY_OPPOSED = 0.2
ALIGNMENT_NOISE = 0.4

# Spell descriptors that carry an alignment, and the axis value they need.
SPELL_DESCRIPTORS = {"Lawful": ("law", 1), "Chaotic": ("law", -1),
                     "Good": ("good", 1), "Evil": ("good", -1)}
# Domains that carry an alignment.
DOMAIN_ALIGNMENT = {"law": ("law", 1), "chaos": ("law", -1),
                    "good": ("good", 1), "evil": ("good", -1)}

# Classes whose alignment must be within one step of their deity's. The SRD
# rule is for clerics; for paladins it is my assumption (no paladin of an
# evil god).
DEITY_BOUND_CLASSES = ("cleric", "paladin")

_LAW = {"L": 1, "N": 0, "C": -1}
_GOOD = {"G": 1, "N": 0, "E": -1}


def axes(code):
    """"LG" -> (1, 1); "N" -> (0, 0); "CE" -> (-1, -1): (law, good)."""
    if code == "N":
        return 0, 0
    return _LAW[code[0]], _GOOD[code[1]]


def steps(first, second):
    """How far apart two alignments are: 0 the same, 1 one step, up to 4."""
    (law1, good1), (law2, good2) = axes(first), axes(second)
    return abs(law1 - law2) + abs(good1 - good2)


def within_one_step(first, second):
    """The cleric rule: one step on one axis at most (LG-NG yes, LG-N no)."""
    return steps(first, second) <= 1


def opposed(first, second):
    """Whether two alignments are opposed on either axis (lawful vs chaotic,
    good vs evil)."""
    (law1, good1), (law2, good2) = axes(first), axes(second)
    return law1 * law2 < 0 or good1 * good2 < 0


def matches(code, axis, value):
    """Whether an alignment is on that side of an axis ("LG" is lawful and good)."""
    law, good = axes(code)
    return (law if axis == "law" else good) == value


def allowed_for(class_allowed, deity_alignment=None, devout=False):
    """The alignments a person can have.

    class_allowed:   the class's allowed alignments (empty: any).
    deity_alignment: the alignment of the deity they follow, or None.
    devout:          True for clerics: within one step of the deity.
    """
    allowed = [code for code in ALIGNMENTS if not class_allowed or code in class_allowed]
    if devout and deity_alignment:
        # Within one step, and neutral only for a neutral deity.
        allowed = [code for code in allowed if within_one_step(code, deity_alignment)
                   and (code != "N" or deity_alignment == "N")]
    return allowed


def compatible_deity(class_allowed, deity_alignment, devout):
    """Whether a person of this class can follow a deity of this alignment."""
    return bool(allowed_for(class_allowed, deity_alignment, devout))


def alignment_weights(rng, allowed, race_tendency=None, deity_alignment=None):
    """Weights for each allowed alignment, with personal noise."""
    weights = {}
    for code in allowed:
        weight = BASE_WEIGHTS.get(code, 1)
        if race_tendency:
            distance = steps(code, race_tendency)
            weight *= RACE_SAME if distance == 0 else RACE_NEAR if distance == 1 else 1
        if deity_alignment:
            distance = steps(code, deity_alignment)
            if distance == 0:
                weight *= DEITY_SAME
            elif distance == 1:
                weight *= DEITY_NEAR
            elif opposed(code, deity_alignment):
                weight *= DEITY_OPPOSED
        weights[code] = weight * math.exp(rng.gauss(0, ALIGNMENT_NOISE))
    return weights


def choose_alignment(seed, index, class_allowed, race_tendency=None, deity_alignment=None,
                     devout=False):
    """One person's alignment, from their own random stream.

    If the rules leave nothing (a paladin of an evil deity), the class's
    rules win and the deity is ignored.
    """
    rng = make_rng(seed, "alignment", index)
    allowed = allowed_for(class_allowed, deity_alignment, devout) or allowed_for(class_allowed)
    return weighted_choice(rng, alignment_weights(rng, allowed, race_tendency, deity_alignment))


def spell_allowed(descriptors, alignment, strict):
    """Whether a caster may take a spell with these descriptors.

    strict: divine casters (cleric, druid, paladin, ranger) cannot cast
    spells of an opposed alignment at all.
    """
    if not strict or not alignment:
        return True
    for descriptor in descriptors:
        if descriptor in SPELL_DESCRIPTORS:
            axis, value = SPELL_DESCRIPTORS[descriptor]
            law, good = axes(alignment)
            own = law if axis == "law" else good
            if own == -value:
                return False
    return True


def spell_alignment_factor(descriptors, alignment):
    """How much more or less likely an aligned spell is for this caster:
    x2 for each descriptor they share, x0.1 for each opposed one."""
    if not alignment:
        return 1.0
    factor = 1.0
    law, good = axes(alignment)
    for descriptor in descriptors:
        if descriptor in SPELL_DESCRIPTORS:
            axis, value = SPELL_DESCRIPTORS[descriptor]
            own = law if axis == "law" else good
            if own == value:
                factor *= 2.0
            elif own == -value:
                factor *= 0.1
    return factor


def domain_allowed(domain_slug, alignment):
    """A cleric takes Good, Evil, Law or Chaos only if their alignment matches."""
    if domain_slug not in DOMAIN_ALIGNMENT or not alignment:
        return True
    axis, value = DOMAIN_ALIGNMENT[domain_slug]
    return matches(alignment, axis, value)

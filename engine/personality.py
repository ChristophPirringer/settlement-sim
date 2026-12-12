"""Personality types: sixteen types on four axes, and how they fit an
alignment. Pure Python, no Django.

The axes are the four pairs of preferences from Jung's psychological types:
where attention goes (I introversion / E extraversion), how one takes in the
world (S sensing / N intuition), how one decides (T thinking / F feeling) and
how one lives (J judging, settled and planned / P perceiving, open and
spontaneous). A type is one letter of each pair, e.g. "ISTJ". The names and
descriptions are the project's own (rules.PersonalityType, house data).

Fit with alignment (a project decision): a type has weights for the
alignment's two axes, {"lawful", "chaotic", "good", "evil"} (neutral counts
1). By default J leans lawful and P chaotic, F leans a little to good and T a
little to evil; I/E and S/N do not touch alignment. A person's type is drawn
among all types by base weight x the weights of their alignment
(choose_personality), so a lawful person is more often a J, but not always.
"""

from functools import lru_cache

AXES = ("IE", "SN", "TF", "JP")
# A type this much less likely than for a true neutral is "unusual" for the
# alignment: both of its axes go against the type (e.g. a lawful good ESTP).
# The sheet warns (world/sheet.py).
UNUSUAL = 0.55

LAW = {"L": "lawful", "C": "chaotic"}
MORAL = {"G": "good", "E": "evil"}


def is_code(code):
    return (isinstance(code, str) and len(code) == 4
            and all(letter in axis for letter, axis in zip(code, AXES)))


def default_weights(code):
    """The alignment weights a type gets from its letters."""
    judging = code[3] == "J"
    feeling = code[2] == "F"
    return {"lawful": 1.6 if judging else 0.6, "chaotic": 0.6 if judging else 1.6,
            "good": 1.3 if feeling else 0.85, "evil": 0.7 if feeling else 1.15}


def validate_personality(code, weights):
    """Raise ValueError if a type's code or alignment weights are malformed."""
    if not is_code(code):
        raise ValueError("The code must be four letters, one of each pair: I/E, S/N, T/F, J/P (e.g. ISTJ).")
    if not isinstance(weights, dict) or set(weights) != {"lawful", "chaotic", "good", "evil"}:
        raise ValueError('Alignment weights must be {"lawful", "chaotic", "good", "evil"}: numbers.')
    for key, value in weights.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{key}: the weight must be a number, 0 or more.")


def alignment_fit(weights, alignment):
    """How much likelier (above 1) or rarer (below 1) a type is for an
    alignment ("LG", "N", "CE", ...) than for a true neutral."""
    fit = 1.0
    if alignment and alignment != "N":
        law, moral = alignment[0], alignment[-1]
        if law in LAW:
            fit *= weights.get(LAW[law], 1)
        if moral in MORAL:
            fit *= weights.get(MORAL[moral], 1)
    return fit


def unusual(weights, alignment):
    """True if the type is much rarer than usual for the alignment."""
    return alignment_fit(weights, alignment) < UNUSUAL


def choose_personality(rng, types, alignment):
    """Draw a type: types is [(code, base weight, alignment weights)],
    in a fixed order. Returns the code, or None without types."""
    weighted = [(code, base * alignment_fit(weights, alignment)) for code, base, weights in types]
    total = sum(weight for _code, weight in weighted)
    if total <= 0:
        return None
    pick = rng.random() * total
    for code, weight in weighted:
        pick -= weight
        if pick < 0:
            return code
    return weighted[-1][0]


@lru_cache(maxsize=1024)
def compatibility(a, b):
    """How well two types get on, roughly -0.4 to +0.6 (engine/relationships.py).

    A project decision, kept simple: a shared way of seeing the world (S/N)
    matters most, then a shared way of living (J/P); a shared way of
    deciding (T/F) helps a little; opposite in everything grates."""
    if not (is_code(a) and is_code(b)):
        return 0.0
    same = [x == y for x, y in zip(a, b)]
    score = 0.3 * same[1] + 0.15 * same[3] + 0.1 * same[2] + 0.05 * same[0]
    if not any(same):
        score -= 0.4
    return score

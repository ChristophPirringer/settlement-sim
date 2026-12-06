"""Turning settlement parameters into probabilities (the weight rules).

Pure Python: the database models for rules come later and only feed
Rule objects into effective_weight().
"""
from dataclasses import dataclass

NEUTRAL = 50  # slider value meaning "typical"; scale rules have no effect here
MAX_VALUE = 100


@dataclass(frozen=True)  # frozen: a Rule cannot be changed after creation
class Rule:
    """One rule. Exactly one of the three fields must be filled in."""

    requires_tag: str = ""   # gate: the settlement must have this tag
    forbids_tag: str = ""    # gate: the settlement must NOT have this tag
    parameter: str = ""      # scale: name of a slider, e.g. "militarization"
    strength: float = 1.0    # scale: multiplier at slider value 100 (see below)

    def __post_init__(self):
        filled = sum(bool(x) for x in (self.requires_tag, self.forbids_tag, self.parameter))
        if filled != 1:
            raise ValueError("A Rule needs exactly one of: requires_tag, forbids_tag, parameter.")


def scale_multiplier(strength, value):
    """Multiplier for a slider value: strength ** ((value - 50) / 50).

    value 50 gives 1, value 100 gives `strength`, value 0 gives 1 / strength.
    """
    if strength <= 0:
        raise ValueError("Strength must be greater than zero.")
    if not 0 <= value <= MAX_VALUE:
        raise ValueError(f"Slider values must be between 0 and {MAX_VALUE}.")
    return strength ** ((value - NEUTRAL) / NEUTRAL)


def effective_weight(base_weight, rules, parameters, tags):
    """The final weight of one candidate in one settlement.

    base_weight: the candidate's own weight (e.g. CharacterClass.base_weight)
    rules:       the Rule objects that apply to this candidate
    parameters:  dict of slider name -> value, e.g. {"militarization": 80}
    tags:        set of settlement tags, e.g. {"coastal", "water"}
    """
    weight = float(base_weight)
    for rule in rules:
        # Gates first: any failed gate rules the candidate out completely.
        if rule.requires_tag and rule.requires_tag not in tags:
            return 0.0
        if rule.forbids_tag and rule.forbids_tag in tags:
            return 0.0
        if rule.parameter:
            if rule.parameter not in parameters:
                # A typo in a rule must be loud, never silently ignored.
                raise ValueError(f"Rule refers to unknown parameter {rule.parameter!r}.")
            weight *= scale_multiplier(rule.strength, parameters[rule.parameter])
    return weight
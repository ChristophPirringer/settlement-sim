"""Turning settlement parameters into probabilities (the weight rules).

Pure Python: the database models for rules feed Rule objects into
effective_weight() and nothing here depends on Django.
"""
from dataclasses import dataclass

NEUTRAL = 50  # slider value meaning "typical"; scale rules have no effect here
MAX_VALUE = 100


@dataclass(frozen=True)  # frozen: a Rule cannot be changed after creation
class Rule:
    """One rule. Exactly one of the first four fields must be filled in.

    requires_tag: gate: the settlement must have this tag
    forbids_tag:  gate: the settlement must NOT have this tag
    boost_tag:    soft: weight x strength if the settlement has this tag. Strength above 1 boosts; below 1 reduces (but never to zero).
    parameter:    scale: name of a slider, e.g. "militarization"
    strength:     the multiplier for boost_tag, or the multiplier at slider
                  value 100 for parameter. Must be greater than zero.
    """

    requires_tag: str = ""
    forbids_tag: str = ""
    boost_tag: str = ""
    parameter: str = ""
    strength: float = 1.0

    def __post_init__(self):
        conditions = (self.requires_tag, self.forbids_tag, self.boost_tag, self.parameter)
        if sum(bool(c) for c in conditions) != 1:
            raise ValueError(
                "A Rule needs exactly one of: requires_tag, forbids_tag, boost_tag, parameter."
            )
        if self.strength <= 0:
            raise ValueError("Strength must be greater than zero.")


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
        # Boosts only ever help: a missing tag changes nothing.
        if rule.boost_tag and rule.boost_tag in tags:
            weight *= rule.strength
        if rule.parameter:
            if rule.parameter not in parameters:
                # A typo in a rule must be loud, never silently ignored.
                raise ValueError(f"Rule refers to unknown parameter {rule.parameter!r}.")
            weight *= scale_multiplier(rule.strength, parameters[rule.parameter])
    return weight
import pytest

from engine.effects import (
    BONUS_TYPES,
    SAVES,
    STACKING_TYPES,
    conditional_extras,
    describe_effect,
    expand_target,
    stacked_total,
    summarize,
    target_label,
    total_bonus,
    validate_effect,
    validate_effects,
)


def effect(target, bonus, type_="racial", condition=None):
    """Build an effect dictionary; the condition is only added if given."""
    result = {"target": target, "bonus": bonus, "type": type_}
    if condition:
        result["condition"] = condition
    return result


HALFLING_SAVES = [effect("save.all", 1), effect("save.all", 2, "morale", "fear")]
DWARF_SAVES = [
    effect("save.all", 2, "racial", "poison"),
    effect("save.all", 2, "racial", "spells and spell-like abilities"),
]


def test_valid_effects_pass_validation():
    for valid in (
        effect("save.fort", 2),
        effect("save.all", 2, "racial", "poison"),
        effect("skill.listen", 2),
        effect("skill.gather-information", 2),
        effect("ac", 4, "dodge", "giants"),
        effect("attack", -2),
        effect("skill_points", 1, "untyped"),
    ):
        validate_effect(valid)


@pytest.mark.parametrize("bad", [
    "bonus",                                                            # not a dictionary
    {"bonus": 2, "type": "racial"},                                     # no target
    {"target": "flight", "bonus": 2, "type": "racial"},                  # unknown target
    {"target": "skill.Listen", "bonus": 2, "type": "racial"},           # capital letter
    {"target": "skill.", "bonus": 2, "type": "racial"},                 # empty skill name
    {"target": "ac", "bonus": 0, "type": "racial"},                     # zero
    {"target": "ac", "bonus": "2", "type": "racial"},                   # text, not a number
    {"target": "ac", "bonus": True, "type": "racial"},                  # a boolean
    {"target": "ac", "bonus": 2.5, "type": "racial"},                   # not a whole number
    {"target": "ac", "bonus": 2, "type": "magical"},                    # unknown type
    {"target": "ac", "bonus": 2},                                       # no type
    {"target": "ac", "bonus": 2, "type": "racial", "condition": ""},    # empty condition
    {"target": "ac", "bonus": 2, "type": "racial", "condition": 5},     # condition not text
    {"target": "ac", "bonus": 2, "type": "racial", "extra": 1},         # unknown key
    {"target": "ac", "type": "racial"},                                 # no bonus
])
def test_invalid_effects_are_rejected(bad):
    with pytest.raises(ValueError):
        validate_effect(bad)


def test_a_list_of_effects_is_checked_item_by_item():
    validate_effects([])
    validate_effects([effect("ac", 1)])

    with pytest.raises(ValueError, match="Effect 2"):
        validate_effects([effect("ac", 1), {"target": "nonsense", "bonus": 1, "type": "racial"}])


def test_effects_must_be_a_list():
    with pytest.raises(ValueError):
        validate_effects("ac")
    with pytest.raises(ValueError):
        validate_effects({"target": "ac"})


@pytest.mark.parametrize("pairs, expected", [
    ([("racial", 2), ("racial", 2)], 2),          # the same type does not stack
    ([("racial", 2), ("racial", 1)], 2),          # only the highest counts
    ([("racial", 2), ("morale", 2)], 4),          # different types stack
    ([("dodge", 1), ("dodge", 1)], 2),            # dodge stacks
    ([("untyped", 3), ("untyped", 1)], 4),        # untyped stacks
    ([("circumstance", 2), ("circumstance", 2)], 4),
    ([("racial", -2), ("racial", -2)], -4),       # penalties always stack
    ([("racial", 2), ("racial", -1)], 1),         # a penalty reduces a bonus
    ([], 0),
])
def test_stacking(pairs, expected):
    effects = [effect("ac", bonus, kind) for kind, bonus in pairs]

    assert stacked_total(effects) == expected


def test_stacking_types_are_bonus_types():
    assert STACKING_TYPES <= BONUS_TYPES


def test_all_expands_to_the_three_saves():
    assert expand_target("save.all") == SAVES
    assert expand_target("ac") == ("ac",)


def test_total_bonus_applies_save_all_to_every_save():
    for save in SAVES:
        assert total_bonus(HALFLING_SAVES, save) == 1  # the fear bonus is conditional


def test_no_matching_effects_means_zero():
    assert total_bonus(HALFLING_SAVES, "skill.listen") == 0
    assert total_bonus([], "ac") == 0


def test_the_halfling_has_three_against_fear():
    # +1 racial always, and +2 morale against fear: different types stack.
    assert conditional_extras(HALFLING_SAVES, "save.will") == {"fear": 2}


def test_the_dwarf_gets_extras_in_two_situations():
    assert total_bonus(DWARF_SAVES, "save.fort") == 0
    assert conditional_extras(DWARF_SAVES, "save.fort") == {
        "poison": 2, "spells and spell-like abilities": 2,
    }


def test_conditional_extras_respect_stacking():
    # +1 racial always, +2 racial in a situation: only 1 more, not 2.
    assert conditional_extras([effect("save.all", 1), effect("save.all", 2, "racial", "x")], "save.fort") == {"x": 1}
    # +3 natural armor always, +2 natural armor in a situation: nothing more.
    assert conditional_extras(
        [effect("ac", 3, "natural_armor"), effect("ac", 2, "natural_armor", "x")], "ac") == {}


def test_summarize_covers_every_save_for_save_all():
    assert summarize(HALFLING_SAVES) == {save: (1, {"fear": 2}) for save in SAVES}


def test_summarize_separates_always_and_conditional():
    result = summarize([effect("skill.listen", 2), effect("ac", 4, "dodge", "giants")])

    assert result == {"skill.listen": (2, {}), "ac": (0, {"giants": 4})}


@pytest.mark.parametrize("target, label", [
    ("save.fort", "Fortitude saves"),
    ("save.ref", "Reflex saves"),
    ("save.will", "Will saves"),
    ("save.all", "all saving throws"),
    ("ac", "AC"),
    ("attack", "attack rolls"),
    ("skill_points", "skill points per level"),
    ("bonus_feats", "bonus feats"),
    ("skill.listen", "Listen checks"),
    ("skill.gather-information", "Gather Information checks"),
])
def test_target_labels(target, label):
    assert target_label(target) == label


def test_describing_a_bonus():
    assert describe_effect(effect("skill.listen", 2)) == "+2 racial bonus to Listen checks"


def test_describing_a_conditional_bonus():
    assert describe_effect(effect("ac", 4, "dodge", "giants")) == "+4 dodge bonus to AC (giants)"


def test_describing_a_penalty():
    assert describe_effect(effect("attack", -2)) == "-2 racial penalty to attack rolls"

def test_initiative_is_a_valid_target():
    validate_effect(effect("initiative", 4, "untyped"))

    assert target_label("initiative") == "initiative"
    assert describe_effect(effect("initiative", 4, "untyped")) == "+4 untyped bonus to initiative"
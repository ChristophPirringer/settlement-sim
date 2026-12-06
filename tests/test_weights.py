import pytest

from engine.weights import Rule, effective_weight, scale_multiplier


def test_neutral_value_leaves_weight_unchanged():
    assert scale_multiplier(3, 50) == pytest.approx(1.0)


@pytest.mark.parametrize("strength, value, expected", [
    (3, 100, 3.0),          # most militarized: three times as likely
    (3, 0, 1 / 3),          # least militarized: a third as likely
    (3, 75, 3 ** 0.5),      # halfway between: the square root
    (0.5, 100, 0.5),        # strength below 1: rarer as the slider rises
])
def test_scale_multiplier(strength, value, expected):
    assert scale_multiplier(strength, value) == pytest.approx(expected)


def test_missing_required_tag_gives_zero():
    # "Fishers require water": a desert settlement without water has none.
    rules = [Rule(requires_tag="water")]
    assert effective_weight(100, rules, {}, {"desert"}) == 0.0


def test_forbidden_tag_gives_zero():
    rules = [Rule(forbids_tag="underground")]
    assert effective_weight(100, rules, {}, {"underground"}) == 0.0


def test_gates_pass_when_tags_match():
    rules = [Rule(requires_tag="water"), Rule(forbids_tag="desert")]
    assert effective_weight(100, rules, {}, {"water", "coastal"}) == 100.0


def test_scale_rules_multiply_together():
    rules = [
        Rule(parameter="militarization", strength=3),
        Rule(parameter="wealth", strength=2),
    ]
    params = {"militarization": 100, "wealth": 100}

    assert effective_weight(10, rules, params, set()) == pytest.approx(60.0)  # 10 x 3 x 2


def test_unknown_parameter_fails_loudly():
    rules = [Rule(parameter="typo", strength=2)]
    with pytest.raises(ValueError):
        effective_weight(10, rules, {"wealth": 50}, set())


def test_invalid_strength_is_rejected():
    with pytest.raises(ValueError):
        scale_multiplier(0, 50)


def test_no_rules_returns_the_base_weight():
    assert effective_weight(25, [], {}, set()) == 25.0


def test_a_rule_needs_exactly_one_condition():
    with pytest.raises(ValueError):
        Rule()  # nothing filled in
    with pytest.raises(ValueError):
        Rule(requires_tag="water", forbids_tag="desert")  # two filled in

def test_boost_tag_multiplies_only_when_the_tag_is_present():
    rules = [Rule(boost_tag="forest", strength=3)]

    assert effective_weight(10, rules, {}, {"forest"}) == pytest.approx(30.0)
    # A boost is not a gate: without the tag the weight is unchanged, not zero.
    assert effective_weight(10, rules, {}, {"desert"}) == pytest.approx(10.0)


def test_rule_strength_must_be_positive():
    with pytest.raises(ValueError):
        Rule(boost_tag="forest", strength=0)

def test_boost_tag_below_one_reduces_the_weight():
    # "Polluted settlements have fewer druids."
    rules = [Rule(boost_tag="polluted", strength=0.3)]

    assert effective_weight(100, rules, {}, {"polluted"}) == pytest.approx(30.0)
    assert effective_weight(100, rules, {}, set()) == pytest.approx(100.0)
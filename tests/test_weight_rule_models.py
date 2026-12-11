import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from accounts.roles import MODERATOR
from engine.weights import effective_weight
from rules.models import CharacterClass, ClassWeightRule, Source

pytestmark = pytest.mark.django_db


@pytest.fixture
def warrior(empty_rules):
    """A minimal class to hang rules on."""
    source = Source.objects.create(name="SRD", abbreviation="SRD", is_srd=True)
    return CharacterClass.objects.create(
        name="Warrior", slug="warrior", source=source, class_type="npc", hit_die=8,
        bab_progression="full", fort_progression="good",
        ref_progression="poor", will_progression="poor", base_weight=500,
    )


def test_scale_rule_becomes_an_engine_rule(warrior):
    rule = ClassWeightRule.objects.create(
        character_class=warrior, parameter="militarization", strength=3)

    weight = effective_weight(
        warrior.base_weight, [rule.to_engine_rule()], {"militarization": 100}, set())

    assert weight == pytest.approx(1500)  # 500 x 3


def test_boost_rule_becomes_an_engine_rule(warrior):
    rule = ClassWeightRule.objects.create(
        character_class=warrior, boost_tag="coastal", strength=2)
    rules = [rule.to_engine_rule()]

    assert effective_weight(10, rules, {}, {"coastal"}) == pytest.approx(20)
    assert effective_weight(10, rules, {}, set()) == pytest.approx(10)


def test_a_rule_needs_exactly_one_condition(warrior):
    with pytest.raises(ValidationError):
        ClassWeightRule(character_class=warrior).full_clean()  # nothing filled in

    with pytest.raises(ValidationError):
        ClassWeightRule(
            character_class=warrior, requires_tag="water", parameter="wealth"
        ).full_clean()  # two filled in

    # One condition is valid: this raises nothing.
    ClassWeightRule(character_class=warrior, requires_tag="water").full_clean()


def test_unknown_slider_name_is_rejected(warrior):
    rule = ClassWeightRule(character_class=warrior, parameter="coolness", strength=2)

    with pytest.raises(ValidationError):
        rule.full_clean()


def test_deleting_a_class_deletes_its_rules(warrior):
    ClassWeightRule.objects.create(character_class=warrior, requires_tag="water")

    warrior.delete()

    assert ClassWeightRule.objects.count() == 0


def test_moderators_can_edit_weight_rules():
    group = Group.objects.get(name=MODERATOR)
    codenames = set(group.permissions.values_list("codename", flat=True))

    assert {
        "add_classweightrule", "change_classweightrule",
        "delete_classweightrule", "view_classweightrule",
        "add_deityweightrule", "change_deityweightrule",
        "delete_deityweightrule", "view_deityweightrule",
    } <= codenames

def test_rule_description_says_whether_it_boosts_or_reduces(warrior):
    boost = ClassWeightRule(character_class=warrior, boost_tag="coastal", strength=2)
    reduce = ClassWeightRule(character_class=warrior, boost_tag="polluted", strength=0.3)

    assert "boosted" in str(boost)
    assert "reduced" in str(reduce)
import pytest
from django.core.management import call_command

from engine.parameters import TAGS
from rules.models import ClassWeightRule, Deity, DeityWeightRule

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def loaded():
    call_command("load_srd")


def test_rules_are_loaded():
    assert ClassWeightRule.objects.count() == 25
    assert DeityWeightRule.objects.count() == 20


def test_loading_twice_creates_no_duplicate_rules():
    call_command("load_srd")  # a second run on top of the fixture's run

    assert ClassWeightRule.objects.count() == 25
    assert DeityWeightRule.objects.count() == 20


def test_every_loaded_rule_is_valid():
    for rule in list(ClassWeightRule.objects.all()) + list(DeityWeightRule.objects.all()):
        rule.full_clean()


def test_every_tag_used_in_the_rules_is_a_known_tag():
    """Catches typos such as 'forrest', which would create a rule that never fires."""
    rules = list(ClassWeightRule.objects.all()) + list(DeityWeightRule.objects.all())
    for rule in rules:
        used = {rule.requires_tag, rule.forbids_tag, rule.boost_tag} - {""}
        assert used <= set(TAGS), f"{rule} uses an unknown tag"


def test_underground_deities_are_exactly_the_gated_ones():
    """A deity worshiped only underground must require the underground tag,
    and no other deity may. This keeps two pieces of data consistent."""
    marked = set(
        Deity.objects.filter(worship_style="underground").values_list("slug", flat=True)
    )
    gated = set(
        DeityWeightRule.objects.filter(requires_tag="underground")
        .values_list("deity__slug", flat=True)
    )

    assert marked == gated
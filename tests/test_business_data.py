import pytest
from django.core.management import call_command

from engine.parameters import TAGS, with_defaults
from rules.models import BusinessType, BusinessWeightRule
from rules.weighting import business_multipliers

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def loaded():
    call_command("load_srd")


def test_all_52_business_types_are_loaded():
    assert BusinessType.objects.count() == 52


def test_support_values_match_the_pdf():
    values = dict(BusinessType.objects.values_list("slug", "support_value"))

    assert values["shoemakers"] == 150
    assert values["taverns-restaurants"] == 400
    assert values["blacksmiths"] == 1500
    assert values["inns"] == 2000
    assert values["magic-shops"] == 2800
    assert values["booksellers"] == 6300


def test_rules_are_loaded_and_loading_twice_creates_no_duplicates():
    assert BusinessWeightRule.objects.count() == 24

    call_command("load_srd")

    assert BusinessWeightRule.objects.count() == 24
    assert BusinessType.objects.count() == 52


def test_all_business_data_passes_model_validation():
    for entry in list(BusinessType.objects.all()) + list(BusinessWeightRule.objects.all()):
        entry.full_clean()


def test_business_rules_only_use_known_tags():
    for rule in BusinessWeightRule.objects.all():
        used = {rule.requires_tag, rule.forbids_tag, rule.boost_tag} - {""}
        assert used <= set(TAGS), f"{rule} uses an unknown tag"


def test_fishmongers_need_water_and_like_the_coast():
    params = with_defaults({})

    assert business_multipliers(params, set())["fishmongers"] == 0
    assert business_multipliers(params, {"water"})["fishmongers"] == pytest.approx(1.0)
    assert business_multipliers(params, {"water", "coastal"})["fishmongers"] == pytest.approx(2.0)


def test_militarization_changes_the_number_of_blacksmiths():
    warlike = business_multipliers(with_defaults({"militarization": 100}), set())
    peaceful = business_multipliers(with_defaults({"militarization": 0}), set())

    assert warlike["blacksmiths"] == pytest.approx(1.5)
    assert peaceful["blacksmiths"] == pytest.approx(1 / 1.5)
    assert warlike["bakers"] == pytest.approx(1.0)  # no rule, so no effect
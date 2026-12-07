import pytest

from rules.models import Race

pytestmark = pytest.mark.django_db


def test_srd_races_have_the_expected_base_weights(srd_loaded):
    weights = dict(Race.objects.values_list("slug", "base_weight"))

    assert weights == {
        "human": 79, "halfling": 9, "elf": 5, "dwarf": 3,
        "gnome": 2, "half-elf": 1, "half-orc": 1,
    }
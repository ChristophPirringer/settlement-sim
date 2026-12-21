"""Tag groups: climate, terrain, water, conditions; derived tags; slider shifts."""
import pytest
from django.core.exceptions import ValidationError

from engine.parameters import (
    CONDITION_SHIFTS, PARAMETERS, TAG_GROUPS, TAGS, full_tags, shift_parameters, with_defaults,
)
from world.forms import SettlementForm
from world.models import Settlement

pytestmark = pytest.mark.django_db


def test_every_group_tag_is_known_and_slugs_are_unique():
    slugs = [slug for _key, (_label, tags) in TAG_GROUPS.items() for slug in tags]
    assert len(slugs) == len(set(slugs))
    assert set(slugs) <= set(TAGS)
    # The old tags still exist, so the rules data keeps working.
    assert {"water", "coastal", "desert", "forest", "mountain", "underground", "polluted"} <= set(TAGS)


def test_condition_shifts_name_real_conditions_and_sliders():
    for tag, shifts in CONDITION_SHIFTS.items():
        assert tag in TAG_GROUPS["conditions"][1]
        assert set(shifts) <= set(PARAMETERS)


def test_water_is_derived_and_temperate_is_the_default():
    assert full_tags(["lake"]) == {"lake", "water", "harbour", "temperate"}
    assert full_tags(["arid", "desert"]) == {"arid", "desert"}


def test_shifts_stay_within_the_slider_range():
    values = with_defaults({"militarization": 90, "wealth": 10})
    shifted = shift_parameters(values, {"fortress", "war-torn"})
    assert shifted["militarization"] == 100
    assert shifted["wealth"] == 0
    assert shift_parameters(values, set()) == values


def test_two_climates_are_rejected(module_owner):
    owner = module_owner
    town = Settlement(owner=owner, name="Odd", population=500, tags=["arctic", "tropical"])
    with pytest.raises(ValidationError):
        town.full_clean()


def test_effective_parameters_include_condition_shifts(module_owner):
    owner = module_owner
    town = Settlement(owner=owner, name="Keep", population=500, tags=["fortress"],
                      parameters={"militarization": 50})
    assert town.chosen_parameters["militarization"] == 50
    assert town.effective_parameters["militarization"] == 75


def test_form_shows_saved_tags_in_their_groups(module_owner, srd_loaded):
    owner = module_owner
    town = Settlement(owner=owner, name="Bay", population=500, tags=["cold", "coastal", "port"])
    form = SettlementForm(instance=town, owner=owner)
    assert form["tags_climate"].initial == "cold"
    assert form["tags_water"].initial == ["coastal"]
    assert form["tags_conditions"].initial == ["port"]
    assert form["tags_terrain"].initial == []
    # The sliders show the chosen values, not the shifted ones.
    town.parameters = {"trade_access": 50}
    form = SettlementForm(instance=town, owner=owner)
    assert form["param_trade_access"].initial == 50


def test_an_island_is_coastal_and_a_port_has_water():
    assert {"coastal", "water"} <= full_tags(["island"])
    assert "water" in full_tags(["port"])


def test_conditions_change_business_weights(srd_loaded):
    from rules.weighting import business_multipliers

    values = with_defaults({})
    plain = business_multipliers(values, full_tags(["coastal"]))
    port = business_multipliers(values, full_tags(["coastal", "port"]))
    assert port["harbour-offices"] == pytest.approx(plain["harbour-offices"] * 3)
    assert port["shoemakers"] == plain["shoemakers"]

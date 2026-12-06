import pytest

from engine.parameters import with_defaults
from rules.weighting import class_weights, deity_weights

pytestmark = pytest.mark.django_db


def test_militarization_shifts_class_shares(srd_loaded):
    peaceful = class_weights(with_defaults({"militarization": 0}), set())
    warlike = class_weights(with_defaults({"militarization": 100}), set())

    def warrior_share(weights):
        return weights["warrior"] / sum(weights.values())

    assert warrior_share(warlike) > warrior_share(peaceful)
    # Strength 3: x3 at 100 and x1/3 at 0, so the raw weights differ by 9.
    assert warlike["warrior"] / peaceful["warrior"] == pytest.approx(9.0)


def test_polluted_settlements_have_fewer_druids(srd_loaded):
    params = with_defaults({})
    clean = class_weights(params, set())
    polluted = class_weights(params, {"polluted"})

    assert polluted["druid"] / clean["druid"] == pytest.approx(0.25)


def test_forest_boosts_rangers(srd_loaded):
    params = with_defaults({})
    plain = class_weights(params, set())
    forest = class_weights(params, {"forest"})

    assert forest["ranger"] / plain["ranger"] == pytest.approx(3.0)


def test_underground_deities_need_the_tag(srd_loaded):
    params = with_defaults({})

    surface = deity_weights(params, set())
    cave = deity_weights(params, {"underground"})

    assert surface["lolth"] == 0
    assert cave["lolth"] > 0
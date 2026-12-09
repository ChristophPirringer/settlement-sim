import pytest
from django.core.management import call_command

from engine.parameters import with_defaults
from rules.models import Deity, Source
from rules.weighting import deity_weights

pytestmark = pytest.mark.django_db

# A settlement with a human majority, as the default race mix produces.
HUMAN_TOWN = {
    "human": 0.79, "halfling": 0.09, "elf": 0.05, "dwarf": 0.03,
    "gnome": 0.02, "half-elf": 0.01, "half-orc": 0.01,
}


@pytest.fixture(autouse=True)
def loaded():
    call_command("load_srd")


def weights(race_shares=None, tags=()):
    return deity_weights(with_defaults({}), set(tags), race_shares)


def test_default_base_weights_follow_rank_and_worship_style():
    base = dict(Deity.objects.values_list("slug", "base_weight"))

    assert base["pelor"] == 100       # greater, open
    assert base["heironeous"] == 60   # intermediate, open
    assert base["bahamut"] == 15      # lesser, open
    assert base["zuoken"] == 5        # demigod
    assert base["nerull"] == 20       # greater, hidden: 100 x 0.2
    assert base["orcus"] == 1         # demon lord, hidden: 0.6, but never below 1


def test_greater_deities_outweigh_lesser_ones():
    w = weights()

    assert w["pelor"] > w["heironeous"] > w["bahamut"]


def test_hidden_faiths_are_rarer_than_open_ones_of_the_same_rank():
    w = weights()

    assert w["nerull"] < w["pelor"]
    assert w["erythnul"] < w["kord"]


def test_racial_deities_follow_the_races_of_the_settlement():
    dwarven = dict(HUMAN_TOWN, dwarf=0.5, human=0.32)

    assert weights(dwarven)["moradin"] > weights(HUMAN_TOWN)["moradin"]
    # Half the town is dwarves: halfway up the curve, twice the normal weight.
    assert weights(dwarven)["moradin"] == pytest.approx(200.0)


def test_universal_deities_ignore_race():
    assert weights(HUMAN_TOWN)["pelor"] == weights({"elf": 1.0})["pelor"]


def test_without_race_information_the_affinity_is_ignored():
    assert weights(None)["moradin"] == 100


def test_dragon_gods_are_rare_in_a_human_town():
    w = weights(HUMAN_TOWN)

    assert w["bahamut"] < w["pelor"] / 50


def test_gated_deities_stay_gated_whatever_the_races():
    assert weights({"drow": 1.0})["lolth"] == 0
    assert weights({"drow": 1.0}, tags={"underground"})["lolth"] > 0


def test_affinities_are_loaded_and_reloading_keeps_them():
    call_command("load_srd")

    with_affinity = {d.slug: d.racial_affinity for d in Deity.objects.all() if d.racial_affinity}

    assert len(with_affinity) == 20
    assert with_affinity["moradin"] == ["dwarf"]
    assert with_affinity["gruumsh"] == ["orc", "half-orc"]
    assert "pelor" not in with_affinity


def test_every_loaded_deity_passes_validation():
    for deity in Deity.objects.all():
        deity.full_clean()

def test_reloading_does_not_touch_deities_added_by_hand():
    custom = Deity.objects.create(
        name="Custom", slug="custom", source=Source.objects.get(abbreviation="EXT"),
        rank="lesser", alignment="N", racial_affinity=["orc"],
    )

    call_command("load_srd")

    custom.refresh_from_db()
    assert custom.racial_affinity == ["orc"]

def test_a_racial_deity_in_a_town_of_its_race_beats_the_universal_gods():
    orcish = {"half-orc": 0.8, "human": 0.2}

    w = weights(orcish)

    assert w["gruumsh"] == pytest.approx(300.0)
    assert w["gruumsh"] > w["pelor"]


def test_the_racial_boost_has_a_ceiling():
    mostly = weights({"half-orc": 0.8, "human": 0.2})["gruumsh"]
    entirely = weights({"half-orc": 1.0})["gruumsh"]

    assert mostly == pytest.approx(entirely)
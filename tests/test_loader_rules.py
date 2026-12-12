import io
import json
import shutil

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from rules.management.commands import load_srd
from rules.models import BusinessType, Race

pytestmark = pytest.mark.django_db


@pytest.fixture
def data_copy(tmp_path, monkeypatch):
    """A private copy of the seed data, which the loader is pointed at."""
    copy = tmp_path / "srd"
    shutil.copytree(load_srd.DATA_DIR, copy)
    monkeypatch.setattr(load_srd, "DATA_DIR", copy)
    return copy


def edit(path, change):
    """Load a JSON file, let `change` modify its content, and write it back."""
    content = json.loads(path.read_text(encoding="utf-8"))
    change(content)
    path.write_text(json.dumps(content), encoding="utf-8")


def entry(entries, slug):
    return next(e for e in entries if e["slug"] == slug)


def test_rules_inside_business_entries_are_loaded(srd_loaded):
    blacksmiths = BusinessType.objects.get(slug="blacksmiths").weight_rules.get(parameter="militarization")
    fishmongers = BusinessType.objects.get(slug="fishmongers").weight_rules

    assert (blacksmiths.parameter, blacksmiths.strength) == ("militarization", 1.5)
    assert fishmongers.filter(requires_tag="water").exists()
    assert fishmongers.filter(boost_tag="coastal", strength=2.0).exists()


def test_businesses_without_rules_have_none(srd_loaded):
    assert BusinessType.objects.get(slug="shoemakers").weight_rules.count() == 0


def test_a_rule_with_a_misspelled_field_is_rejected(data_copy):
    def add_typo(businesses):
        entry(businesses, "inns")["rules"] = [{"parameter": "wealth", "strenght": 2}]

    edit(data_copy / "businesses.json", add_typo)

    with pytest.raises(CommandError):
        call_command("load_srd")


def test_rules_on_an_entry_that_cannot_have_rules_are_rejected(data_copy):
    def add_rules(races):
        races[0]["rules"] = [{"requires_tag": "water"}]

    edit(data_copy / "races.json", add_rules)

    with pytest.raises(CommandError):
        call_command("load_srd")


def test_an_invalid_rule_changes_nothing(data_copy, empty_rules):
    def add_two_conditions(businesses):
        # A rule must have exactly one condition.
        entry(businesses, "inns")["rules"] = [{"requires_tag": "water", "parameter": "wealth"}]

    edit(data_copy / "businesses.json", add_two_conditions)

    with pytest.raises(CommandError):
        call_command("load_srd")

    # The loader works in one transaction: even the races, which were loaded
    # before the broken entry, were rolled back.
    assert Race.objects.count() == 0
    assert BusinessType.objects.count() == 0

def test_class_and_deity_rules_come_from_their_own_files():
    from rules.models import CharacterClass, Deity


    fighter = CharacterClass.objects.get(slug="fighter").weight_rules.get(parameter="militarization")
    assert (fighter.parameter, fighter.strength) == ("militarization", 3.0)
    assert Deity.objects.filter(weight_rules__isnull=False).distinct().count() == 23


def test_race_traits_come_from_races_json_and_shared_traits_are_one_row():
    from rules.models import RacialTrait


    low_light = RacialTrait.objects.get(slug="low-light-vision")
    assert set(low_light.races.values_list("slug", flat=True)) >= {"elf", "gnome"}
    assert RacialTrait.objects.count() == 35


def test_a_shared_trait_that_differs_between_races_stops_the_loader(data_copy):
    def change(races):
        for trait in entry(races, "gnome")["traits"]:
            if trait["slug"] == "low-light-vision":
                trait["description"] = "Something else."

    edit(data_copy / "races.json", change)

    with pytest.raises(CommandError, match="low-light-vision"):
        call_command("load_srd")


def test_a_trait_without_a_slug_stops_the_loader(data_copy):
    edit(data_copy / "races.json", lambda races: entry(races, "human")["traits"].append({"name": "X"}))

    with pytest.raises(CommandError, match="slug"):
        call_command("load_srd")


def test_loading_again_changes_nothing():
    """A second load_srd on top of the session's load creates no duplicates
    and keeps every count."""
    from rules import models

    kinds = (models.Race, models.RacialTrait, models.CharacterClass, models.Domain,
             models.Deity, models.Profession, models.BusinessType, models.Spell,
             models.Feat, models.ClassWeightRule, models.DeityWeightRule,
             models.BusinessWeightRule, models.Source)
    before = {model: model.objects.count() for model in kinds}
    call_command("load_srd", stdout=io.StringIO())
    assert {model: model.objects.count() for model in kinds} == before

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
    blacksmiths = BusinessType.objects.get(slug="blacksmiths").weight_rules.get()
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


def test_an_invalid_rule_changes_nothing(data_copy):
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
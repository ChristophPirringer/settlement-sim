import pytest
from django.core.management import call_command

from rules.models import Deity, Domain

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def loaded():
    """autouse: runs before every test in this file, with no argument needed."""
    call_command("load_srd")


def test_expected_number_of_domains_and_deities():
    assert Domain.objects.count() == 63
    assert Deity.objects.count() == 38
    assert Domain.objects.filter(source__abbreviation="SRD").count() == 22


def test_deity_domains_are_linked():
    heironeous = Deity.objects.get(slug="heironeous")
    slugs = {d.slug for d in heironeous.domains.all()}

    assert {"war", "law", "good"} <= slugs
    # The reverse direction works too: the War domain lists its deities.
    assert heironeous in Domain.objects.get(slug="war").deities.all()


def test_every_deity_has_domains():
    for deity in Deity.objects.all():
        assert deity.domains.count() > 0, deity.name


def test_underground_faiths_are_marked():
    underground = set(
        Deity.objects.filter(worship_style="underground").values_list("slug", flat=True)
    )

    assert underground == {
        "doresain", "falazure", "ilsensine", "kurtulmak", "lolth", "tiamat",
    }


def test_loading_twice_creates_no_duplicates():
    call_command("load_srd")  # a second run on top of the fixture's run

    assert Domain.objects.count() == 63
    assert Deity.objects.count() == 38


def test_all_loaded_entries_pass_model_validation():
    for entry in list(Domain.objects.all()) + list(Deity.objects.all()):
        entry.full_clean()  # checks dropdown values such as rank and alignment
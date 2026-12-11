import json
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from engine.parameters import TAGS, with_defaults
from rules.models import BusinessType, BusinessWeightRule, Profession
from rules.weighting import business_multipliers

pytestmark = pytest.mark.django_db

DATA_DIR = Path(__file__).resolve().parents[1] / "rules" / "data" / "srd"
ENTRIES = json.loads((DATA_DIR / "businesses.json").read_text(encoding="utf-8"))
RULE_COUNT = sum(len(entry.get("rules", [])) for entry in ENTRIES)


@pytest.fixture(autouse=True)
def loaded():
    call_command("load_srd")


def test_all_business_types_are_loaded():
    assert BusinessType.objects.count() == len(ENTRIES) > 150


def test_the_52_types_from_the_pdf_are_all_there():
    assert BusinessType.objects.filter(source__abbreviation="MDME").count() == 52


def test_support_values_match_the_pdf():
    values = dict(BusinessType.objects.values_list("slug", "support_value"))

    assert values["shoemakers"] == 150
    assert values["taverns-restaurants"] == 400
    assert values["blacksmiths"] == 1500
    assert values["inns"] == 2000
    assert values["magic-shops"] == 2800
    assert values["booksellers"] == 6300


def test_rules_are_loaded_and_loading_twice_creates_no_duplicates():
    assert BusinessWeightRule.objects.count() == RULE_COUNT

    call_command("load_srd")

    assert BusinessWeightRule.objects.count() == RULE_COUNT
    assert BusinessType.objects.count() == len(ENTRIES)
    assert Profession.objects.count() == len(
        json.loads((DATA_DIR / "professions.json").read_text(encoding="utf-8")))


def test_all_business_data_passes_model_validation():
    entries = (
        list(BusinessType.objects.all())
        + list(BusinessWeightRule.objects.all())
        + list(Profession.objects.all())
    )
    for entry in entries:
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

def test_every_business_type_employs_professions():
    for business in BusinessType.objects.prefetch_related("professions"):
        assert business.professions.exists(), f"{business.name} has no professions"


def test_professions_are_shared_between_business_types():
    physician = Profession.objects.get(slug="physician")

    assert set(physician.business_types.values_list("slug", flat=True)) == {"doctors", "hospitals"}


def test_some_professions_belong_to_no_business():
    farmer = Profession.objects.get(slug="farmer")

    assert not farmer.business_types.exists()


def test_an_unknown_profession_slug_stops_the_loader(monkeypatch):
    from rules.management.commands import load_srd

    command = load_srd.Command()
    shoemakers = BusinessType.objects.get(slug="shoemakers")
    with pytest.raises(CommandError, match="unknown profession"):
        command._link_professions(shoemakers, ["shoemaker", "no-such-job"])


def test_mines_need_mountains_or_underground_to_be_common():
    params = with_defaults({})
    plain = business_multipliers(params, set())["mines"]

    assert business_multipliers(params, {"mountain"})["mines"] == pytest.approx(5 * plain)
    assert business_multipliers(params, {"underground"})["mines"] == pytest.approx(5 * plain)


def test_harbour_businesses_need_water():
    params = with_defaults({})
    dry = business_multipliers(params, set())

    for slug in ("shipyards", "harbour-offices", "fishing-boats", "sailmakers"):
        assert dry[slug] == 0, slug
    assert business_multipliers(params, {"coastal"})["whaling-stations"] == pytest.approx(1.0)
    assert business_multipliers(params, {"water"})["whaling-stations"] == 0


def test_the_magic_slider_drives_magical_businesses():
    mundane = business_multipliers(with_defaults({"magic": 0}), set())
    magical = business_multipliers(with_defaults({"magic": 100}), set())

    for slug in ("alchemists", "enchanters-workshops", "magical-academies"):
        assert magical[slug] / mundane[slug] >= 9 - 1e-9, slug  # x3 at 100, /3 at 0, or more


def test_basics_name_real_community_sizes():
    from engine.demographics import COMMUNITY_SIZE_NAMES

    basics = BusinessType.objects.exclude(basic_from="")
    assert basics.count() > 20
    assert set(basics.values_list("basic_from", flat=True)) <= set(COMMUNITY_SIZE_NAMES)
    assert BusinessType.objects.get(slug="mills").basic_from == "Hamlet"


def test_every_profession_has_abilities_and_3_5_skills():
    for profession in Profession.objects.all():
        assert len(profession.abilities) >= 2, profession.name
        assert len(profession.skills) >= 2, profession.name
        profession.full_clean()  # checks every skill name against the 3.5 list


def test_a_bad_skill_name_fails_validation():
    from django.core.exceptions import ValidationError

    profession = Profession.objects.get(slug="miller")
    profession.skills = ["Profession (miller)", "Knowledge (cooking)"]
    with pytest.raises(ValidationError):
        profession.full_clean()


def test_every_business_type_has_a_valid_staff_range_and_an_owner_profession():
    for business in BusinessType.objects.select_related("owner_profession"):
        low, high = business.staff
        assert 1 <= low <= high, business.name
        assert business.owner_profession is not None, business.name
        assert business.professions.filter(pk=business.owner_profession.pk).exists()


def test_every_profession_has_a_category():
    from engine.employment import CATEGORIES

    assert set(Profession.objects.values_list("category", flat=True)) <= set(CATEGORIES)
    assert Profession.objects.get(slug="blacksmith").category == "craft"
    assert Profession.objects.get(slug="farmer").category == "farming"


def test_garrisons_hold_soldiers_and_follow_militarization():
    garrison = BusinessType.objects.get(slug="garrisons")
    warlike = business_multipliers(with_defaults({"militarization": 100}), set())

    assert garrison.owner_profession.slug == "garrison-captain"
    assert {"sergeant", "soldier"} <= set(garrison.professions.values_list("slug", flat=True))
    assert warlike["garrisons"] == pytest.approx(3.0)


def test_guards_work_where_they_are_needed():
    places = {
        "town-guard": {"watch-houses"},
        "caravan-guard": {"caravanserais", "trading-houses"},
        "marine": {"shipping-companies"},
    }
    for slug, business_types in places.items():
        guard = Profession.objects.get(slug=slug)
        assert guard.category == "martial"
        assert set(guard.business_types.values_list("slug", flat=True)) == business_types

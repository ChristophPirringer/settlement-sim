"""Notable people are stored in full; everyone else gets their details when
their sheet is first opened, the same as if they had been made at once.
Rules-derived parts (class features, spells per day) are not stored."""
import pytest
from django.test.utils import override_settings
from django.urls import reverse

from engine.familiars import can_have_familiar
from world.details import DETAIL_FIELDS, DetailContext, ensure_details
from world.models import Business, Office, Person

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def towns(make_town):
    full = make_town("Fullham", 1200, 77)
    with override_settings(GENERATE_ALL_DETAILS=False):
        lazy = make_town("Lazyham", 1200, 77)
    return full, lazy


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_only_notable_people_are_stored_in_full(towns):
    _full, lazy = towns
    people = list(Person.objects.filter(settlement=lazy).select_related("character_class"))
    owners = set(Business.objects.filter(settlement=lazy).values_list("owner_id", flat=True))
    holders = set(Office.objects.filter(settlement=lazy).values_list("holder_id", flat=True))
    tops = {}
    for person in people:
        tops.setdefault(person.character_class.slug, set()).add(person.level)
    tops = {slug: sorted(levels, reverse=True)[:2] for slug, levels in tops.items()}
    detailed = [p for p in people if p.detailed]
    assert 0 < len(detailed) < len(people) / 2
    for person in people:
        notable = (person.pk in owners or person.pk in holders
                   or person.level in tops[person.character_class.slug])
        assert person.detailed == notable, person.number
        if not person.detailed:
            assert person.skills == {} and person.feats == [] and person.equipment == []
            assert person.languages == [] and person.familiar == ""


def test_details_made_later_are_the_same_as_made_at_once(towns):
    full, lazy = towns
    complete = {p.index: p for p in Person.objects.filter(settlement=full)}
    later = list(Person.objects.filter(settlement=lazy, detailed=False)
                 .select_related("character_class", "race", "profession", "deity", "partner__race",
                                 "settlement")[:150])
    ctx = DetailContext(lazy)
    for person in later:
        assert ensure_details(person, ctx)
        person.refresh_from_db()
        other = complete[person.index]
        for field in DETAIL_FIELDS + ("hit_points",):
            assert getattr(person, field) == getattr(other, field), (person.number, field)
        assert person.detailed


def test_opening_the_sheet_makes_the_details(owner_client, towns):
    _full, lazy = towns
    person = Person.objects.filter(settlement=lazy, detailed=False, level__gte=1).first()
    html = owner_client.get(reverse("world:person_detail", args=[lazy.pk, person.number])).content.decode()
    person.refresh_from_db()
    assert person.detailed and person.languages
    assert "Skills" in html


def test_rules_derived_parts_are_not_stored(towns):
    full, _lazy = towns
    assert not Person.objects.filter(settlement=full).exclude(class_features=[]).exists()
    for magic in Person.objects.filter(settlement=full).exclude(spellcasting={}).values_list(
            "spellcasting", flat=True):
        assert set(magic) <= {"list", "known", "spellbook", "domains"}
    caster = Person.objects.filter(settlement=full, character_class__slug="wizard").first()
    from world.sheet import prepare

    prepare(caster)
    assert caster.spellcasting["per_day"] and caster.spellcasting["caster_level"] == caster.level
    assert caster.class_features


def test_a_caster_without_a_familiar_says_so(owner_client, towns):
    full, _lazy = towns
    for person in Person.objects.filter(settlement=full, familiar="").select_related("character_class"):
        if can_have_familiar(person.character_class.slug, person.level):
            html = owner_client.get(reverse("world:person_detail", args=[full.pk, person.number])).content.decode()
            assert "could call a familiar, but has not" in html
            return
    pytest.skip("every possible master has a familiar")


def test_everyone_has_a_class_path(towns):
    full, _lazy = towns
    for person in Person.objects.filter(settlement=full).select_related("character_class"):
        assert person.class_levels[0]["class"] == person.character_class.slug
        assert sum(step["levels"] for step in person.class_levels) == person.level

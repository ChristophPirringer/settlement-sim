import pytest
from django.core.exceptions import ValidationError

from rules.models import CharacterClass, Race, Source

pytestmark = pytest.mark.django_db


def test_every_srd_class_has_a_sensible_level_ratio(srd_loaded):
    ratios = dict(CharacterClass.objects.values_list("slug", "level_ratio"))

    assert all(0.05 <= ratio <= 0.9 for ratio in ratios.values())
    assert ratios["commoner"] == pytest.approx(0.1)
    assert ratios["fighter"] == pytest.approx(0.5)


def test_the_favoured_classes_are_loaded(srd_loaded):
    affinities = dict(Race.objects.values_list("slug", "class_affinity"))

    assert affinities["dwarf"] == {"fighter": 2.0}
    assert affinities["elf"] == {"wizard": 2.0}
    assert affinities["gnome"] == {"bard": 2.0}
    assert affinities["half-orc"] == {"barbarian": 2.0}
    assert affinities["halfling"] == {"rogue": 2.0}
    assert affinities["human"] == {}
    assert affinities["half-elf"] == {}


def test_class_affinities_name_existing_classes(srd_loaded):
    known = set(CharacterClass.objects.values_list("slug", flat=True))

    for race in Race.objects.all():
        assert set(race.class_affinity) <= known, race.name


def test_all_loaded_races_and_classes_pass_validation(srd_loaded):
    for entry in list(Race.objects.all()) + list(CharacterClass.objects.all()):
        entry.full_clean()


def test_an_invalid_class_affinity_is_rejected(srd_loaded):
    race = Race(
        name="Test", slug="test", source=Source.objects.get(abbreviation="SRD"),
        class_affinity={"fighter": 0},
    )

    with pytest.raises(ValidationError):
        race.full_clean()

def test_every_srd_class_has_a_valid_ability_priority(srd_loaded):
    from engine.abilities import validate_priority

    for cls in CharacterClass.objects.all():
        validate_priority(cls.ability_priority)


def test_an_invalid_ability_priority_is_rejected(srd_loaded):
    fighter = CharacterClass.objects.get(slug="fighter")
    fighter.ability_priority = ["str"]

    with pytest.raises(ValidationError):
        fighter.full_clean()
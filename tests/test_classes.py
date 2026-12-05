import pytest
from django.core.management import call_command

from rules.models import CharacterClass

pytestmark = pytest.mark.django_db


def test_load_srd_creates_sixteen_classes():
    call_command("load_srd")

    assert CharacterClass.objects.count() == 16
    assert CharacterClass.objects.filter(class_type="npc").count() == 5
    assert CharacterClass.objects.filter(class_type="pc").count() == 11


def test_srd_class_values_match_the_srd():
    call_command("load_srd")

    fighter = CharacterClass.objects.get(slug="fighter")
    assert (fighter.hit_die, fighter.bab_progression) == (10, "full")
    assert fighter.fort_progression == "good"

    wizard = CharacterClass.objects.get(slug="wizard")
    assert (wizard.hit_die, wizard.bab_progression) == (4, "poor")
    assert wizard.will_progression == "good"


def test_loading_classes_twice_creates_no_duplicates():
    call_command("load_srd")
    call_command("load_srd")

    assert CharacterClass.objects.count() == 16


def test_srd_classes_pass_model_validation():
    call_command("load_srd")

    for cls in CharacterClass.objects.all():
        cls.full_clean()  # checks every field, including the dropdown choices


def test_commoner_is_the_most_common_class():
    call_command("load_srd")

    heaviest = CharacterClass.objects.order_by("-base_weight").first()
    assert heaviest.slug == "commoner"
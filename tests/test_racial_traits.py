import json
import shutil

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from accounts.roles import MODERATOR
from engine.effects import summarize
from rules.management.commands import load_srd
from rules.models import Race, RacialTrait, Source

pytestmark = pytest.mark.django_db

TRAIT_COUNTS = {
    "human": 2, "dwarf": 11, "elf": 6, "gnome": 9,
    "half-elf": 6, "half-orc": 2, "halfling": 5,
}


def summary_of(slug):
    """The combined bonuses of one race, from its stored traits."""
    race = Race.objects.prefetch_related("traits").get(slug=slug)
    return summarize([effect for trait in race.traits.all() for effect in trait.effects])


def test_all_35_traits_are_loaded(srd_loaded):
    assert RacialTrait.objects.count() == 35


@pytest.mark.parametrize("slug, count", sorted(TRAIT_COUNTS.items()))
def test_each_race_has_its_traits(srd_loaded, slug, count):
    assert Race.objects.get(slug=slug).traits.count() == count


def test_shared_traits_belong_to_several_races(srd_loaded):
    def races_of(trait):
        return set(RacialTrait.objects.get(slug=trait).races.values_list("slug", flat=True))

    assert races_of("darkvision-60") == {"dwarf", "half-orc"}
    assert races_of("low-light-vision") == {"elf", "gnome", "half-elf"}
    assert races_of("giant-defense") == {"dwarf", "gnome"}


def test_reloading_creates_no_duplicates(srd_loaded):
    call_command("load_srd")

    assert RacialTrait.objects.count() == 35
    assert Race.traits.through.objects.count() == sum(TRAIT_COUNTS.values())


def test_every_loaded_trait_passes_validation(srd_loaded):
    for trait in RacialTrait.objects.all():
        trait.full_clean()  # includes the effect format


def test_the_halfling_has_three_against_fear(srd_loaded):
    summary = summary_of("halfling")

    for save in ("save.fort", "save.ref", "save.will"):
        assert summary[save] == (1, {"fear": 2})
    assert summary["skill.listen"] == (2, {})
    assert summary["attack"] == (0, {"thrown weapons and slings": 1})


def test_the_dwarf_has_its_situational_bonuses(srd_loaded):
    summary = summary_of("dwarf")

    assert summary["save.fort"] == (0, {"poison": 2, "spells and spell-like abilities": 2})
    assert summary["ac"] == (0, {"giants": 4})
    assert summary["attack"] == (0, {"orcs and goblinoids": 1})
    assert summary["skill.search"] == (0, {"unusual stonework": 2})


def test_elf_and_half_elf_senses_and_saves(srd_loaded):
    elf = summary_of("elf")
    half_elf = summary_of("half-elf")

    assert [elf[f"skill.{s}"][0] for s in ("listen", "search", "spot")] == [2, 2, 2]
    assert [half_elf[f"skill.{s}"][0] for s in ("listen", "search", "spot")] == [1, 1, 1]
    assert half_elf["skill.diplomacy"] == (2, {})
    assert elf["save.will"] == (0, {"enchantment spells and effects": 2})
    assert half_elf["save.will"] == (0, {"enchantment spells and effects": 2})


def test_the_human_gets_a_feat_and_a_skill_point(srd_loaded):
    summary = summary_of("human")

    assert summary["bonus_feats"] == (1, {})
    assert summary["skill_points"] == (1, {})


def test_the_model_rejects_a_broken_effect(srd_loaded):
    source = Source.objects.get(abbreviation="SRD")
    trait = RacialTrait(
        name="Broken", slug="broken", source=source, kind="bonus",
        effects=[{"target": "speed", "bonus": 2, "type": "racial"}],
    )

    with pytest.raises(ValidationError):
        trait.full_clean()


def test_a_race_naming_an_unknown_trait_is_rejected(tmp_path, monkeypatch):
    copy = tmp_path / "srd"
    shutil.copytree(load_srd.DATA_DIR, copy)
    monkeypatch.setattr(load_srd, "DATA_DIR", copy)
    path = copy / "races.json"
    races = json.loads(path.read_text(encoding="utf-8"))
    races[0]["traits"] = ["no-such-trait"]
    path.write_text(json.dumps(races), encoding="utf-8")

    with pytest.raises(CommandError):
        call_command("load_srd")

    assert Race.objects.count() == 0  # nothing was saved


def test_moderators_may_edit_racial_traits():
    group = Group.objects.get(name=MODERATOR)
    codenames = set(group.permissions.values_list("codename", flat=True))

    assert {"add_racialtrait", "change_racialtrait", "view_racialtrait"} <= codenames


def test_the_race_page_shows_traits_and_bonuses(member_client, srd_loaded):
    response = member_client.get(reverse("rules:race_detail", args=["halfling"]))

    rows = {row["label"]: row for row in response.context["bonus_rows"]}
    assert response.status_code == 200
    assert len(response.context["trait_rows"]) == 5
    assert rows["Fortitude saves"]["total"] == 1
    assert rows["Fortitude saves"]["extras"] == [("fear", 2)]
    assert "+2 morale bonus to all saving throws (fear)" in response.content.decode()


def test_the_race_page_works_for_a_race_without_traits(member_client, srd_loaded):
    Race.objects.create(name="Plain", slug="plain", source=Source.objects.get(abbreviation="SRD"))

    response = member_client.get(reverse("rules:race_detail", args=["plain"]))

    assert response.status_code == 200
    assert response.context["trait_rows"] == []
    assert response.context["bonus_rows"] == []
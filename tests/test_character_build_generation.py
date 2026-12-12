"""Class features, feats and spells of generated people."""
import pytest
from django.urls import reverse

from engine.feats import REPEATABLE, general_feat_levels
from engine.spellcasting import caster_level
from rules.models import Feat, Race, Spell
from world.generation import generate_people
from world.models import Person, Presence, Settlement
from world.sheet import recompute

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    """Built once for this file (conftest.make_town)."""
    return make_town("Mirewick", 2500, 7, parameters={"magic": 80, "religiosity": 80})


@pytest.fixture
def owner(town):
    return town.owner


def test_everyone_gets_the_feats_of_their_level(town):
    for person in town.people.select_related("character_class", "race"):
        general = [f for f in person.feats if f["source"] in ("level", "race")]
        expected = len(general_feat_levels(person.level))
        if person.race.slug == "human":
            expected += 1
        assert all(1 <= f["level"] <= person.level for f in person.feats)
        # A draw can come up empty when nothing fits; never more than the rules allow.
        assert len(general) <= expected
        assert len(general) >= expected - 1, person.number


def test_feats_meet_their_prerequisites(town):
    feats = {feat.slug: feat for feat in Feat.objects.all()}
    for person in town.people.filter(level__gte=4):
        slugs = [f["slug"] for f in person.feats]
        assert all(slug in feats for slug in slugs)
        for slug in set(slugs) - REPEATABLE:
            assert slugs.count(slug) == 1, (person.number, slug)
        for feat in person.feats:
            if feat["source"] in ("level", "race", "fighter bonus", "wizard bonus"):
                for need in feats[feat["slug"]].prerequisites:
                    if "feat" in need and not need.get("same_choice"):
                        assert need["feat"] in slugs, (person.number, feat["slug"])


def test_fighters_wizards_and_monks_get_their_class_feats(town):
    fighters = town.people.filter(character_class__slug="fighter")
    assert fighters.exists()
    for person in fighters:
        bonus = [f for f in person.feats if f["source"] == "fighter bonus"]
        assert len(bonus) == 1 + person.level // 2
    for person in town.people.filter(character_class__slug="wizard"):
        assert person.feats[0]["slug"] == "scribe-scroll"
    for person in town.people.filter(character_class__slug="monk"):
        assert {"improved-unarmed-strike"} <= {f["slug"] for f in person.feats}


def test_casters_get_slots_and_spells_from_their_list(town):
    spells = {spell.slug: spell for spell in Spell.objects.all()}
    casters = town.people.filter(
        character_class__slug__in=["wizard", "sorcerer", "bard", "cleric", "druid", "adept"])
    assert casters.exists()
    for person in casters.select_related("character_class", "deity"):
        if person.is_multiclass:
            continue  # tests/test_multiclass.py and test_prestige.py
        recompute(person)  # spells per day and caster level are worked out, not stored
        magic = person.spellcasting
        if not magic:  # ability score too low for any spell
            continue
        config = person.character_class.spellcasting
        assert magic["caster_level"] == caster_level(person.level, config)
        for key in ("known", "spellbook"):
            for level, slugs in magic.get(key, {}).items():
                for slug in slugs:
                    assert spells[slug].class_levels[config["list"]] == int(level)
        if person.character_class.slug == "wizard":
            assert "spellbook" in magic
        if person.character_class.slug == "cleric" and person.deity:
            assert set(magic.get("domains", [])) <= set(
                person.deity.domains.values_list("slug", flat=True))


def test_low_level_half_casters_have_no_spells(town):
    for person in town.people.filter(character_class__slug__in=["paladin", "ranger"], level__lt=4):
        assert person.spellcasting == {}


def test_family_records_have_no_build(town):
    others = Person.records.filter(settlement=town).exclude(presence=Presence.RESIDENT)
    assert others.exists()
    assert not others.exclude(feats=[]).exists()


def test_the_person_page_shows_feats_and_spells(client, owner, town):
    client.force_login(owner)
    person = town.people.filter(character_class__slug="wizard").first() or \
        town.people.filter(spellcasting__has_key="per_day").first()
    response = client.get(reverse("world:person_detail", args=[town.pk, person.number]))
    html = response.content.decode()
    assert reverse("rules:feat_detail", args=[person.feats[0]["slug"]]) in html
    assert response.context["magic"]["per_day"]
    assert reverse("rules:class_detail", args=[person.character_class.slug]) in html


def test_alignments_follow_class_and_deity(town):
    from engine.alignment import DEITY_BOUND_CLASSES, within_one_step

    people = list(town.people.select_related("character_class", "deity"))
    assert all(person.alignment for person in people)
    for person in people:
        allowed = person.character_class.allowed_alignments
        assert not allowed or person.alignment in allowed
        if person.character_class.slug in DEITY_BOUND_CLASSES and person.deity:
            assert within_one_step(person.alignment, person.deity.alignment)
        for domain in person.spellcasting.get("domains", ()):
            if domain == "good":
                assert person.alignment.endswith("G")
            if domain == "evil":
                assert person.alignment.endswith("E")
    assert not Person.records.filter(settlement=town).exclude(
        presence=Presence.RESIDENT).exclude(alignment="").exists()

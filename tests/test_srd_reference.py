"""The SRD classes, spells, feats and domains: data, text rendering and pages."""
import pytest
from django.urls import reverse

from rules.models import CharacterClass, Deity, Domain, Feat, Spell
from rules.srd_text import Linker, render

pytestmark = pytest.mark.django_db


# --- data ---------------------------------------------------------------

def test_the_core_rules_are_loaded(srd_loaded):
    assert Spell.objects.count() == 616
    assert Feat.objects.count() == 110
    assert Feat.objects.filter(fighter_bonus=True).count() == 48
    assert CharacterClass.objects.count() == 31


def test_spells_are_on_the_right_lists(srd_loaded):
    fireball = Spell.objects.get(slug="fireball")
    assert fireball.class_levels == {"sorcerer": 3, "wizard": 3}
    assert fireball.school == "Evocation" and fireball.descriptors == ["Fire"]
    cure = Spell.objects.get(slug="cure-light-wounds")
    assert cure.class_levels["cleric"] == 1 and cure.class_levels["ranger"] == 2
    assert cure.domain_levels["healing"] == 1


# Domains from the deity chapter that name 3.0 spells the 3.5 SRD no longer
# has (Emotion, Unbinding, Random Action, Symbol): that level stays empty.
MISSING_DOMAIN_SPELLS = {"charm": 4, "liberation": 9, "madness": 1, "rune": 8}


def test_every_domain_of_a_deity_has_its_spells(srd_loaded):
    for domain in Domain.objects.filter(deities__isnull=False, granted_power__gt="").distinct():
        levels = sorted(spell.domain_levels[domain.slug] for spell in
                        Spell.objects.filter(domain_levels__has_key=domain.slug))
        expected = [lvl for lvl in range(1, 10) if MISSING_DOMAIN_SPELLS.get(domain.slug) != lvl]
        assert levels == expected, domain.slug


def test_feat_prerequisites_name_existing_feats(srd_loaded):
    slugs = set(Feat.objects.values_list("slug", flat=True))
    for feat in Feat.objects.all():
        for need in feat.prerequisites:
            if "feat" in need:
                assert need["feat"] in slugs, feat.slug
    cleave = Feat.objects.get(slug="cleave")
    assert {"feat": "power-attack"} in cleave.prerequisites
    assert {"ability": "str", "minimum": 13} in cleave.prerequisites


def test_class_tables_have_twenty_levels(srd_loaded):
    """Base classes have 20 levels, prestige classes 10 or 5."""
    for cls in CharacterClass.objects.all():
        top = 20 if cls.class_type != "prestige" else len(cls.progression)
        assert top in (5, 10, 20), cls.slug
        assert [row["level"] for row in cls.progression] == list(range(1, top + 1)), cls.slug
    wizard = CharacterClass.objects.get(slug="wizard")
    assert wizard.progression[0]["spells_per_day"][:2] == [3, 1]
    sorcerer = CharacterClass.objects.get(slug="sorcerer")
    assert sorcerer.progression[0]["spells_known"][:2] == [4, 2]


# --- text rendering --------------------------------------------------------

LINKER = Linker(spells=[("Fireball", "fireball"), ("Dispel Magic, Greater", "greater-dispel-magic")],
                feats=[("Power Attack", "power-attack"), ("Run", "run")])


def test_text_is_escaped_and_tables_keep_only_safe_tags():
    html = render('<script>alert(1)</script>\n\n<table class="x" onclick="y"><tr><td>1</td></tr></table>')
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<table><tr><td>1</td></tr></table>" in html
    assert "onclick" not in html


def test_italic_spell_names_and_feat_names_become_links():
    html = render("Cast _fireball_ or _greater dispel magic_ with Power Attack. Run!", LINKER)
    assert '<em><a href="/rules/spells/fireball/">fireball</a></em>' in html
    assert 'href="/rules/spells/greater-dispel-magic/"' in html
    assert '<a href="/rules/feats/power-attack/">Power Attack</a>' in html
    assert "/rules/feats/run/" not in html  # too common a word to link


def test_a_page_does_not_link_to_itself():
    html = render("The _fireball_ bursts.", LINKER.for_page("/rules/spells/fireball/"))
    assert "<a " not in html and "<em>fireball</em>" in html


def test_lists_headings_and_web_links():
    html = render("# Title\n\n- one\n- two\n\nSee [the site](https://example.com).")
    assert "<h3>Title</h3>" in html and "<ul><li>one</li><li>two</li></ul>" in html
    assert '<a href="https://example.com" rel="noopener">the site</a>' in html
    assert 'href="javascript' not in render("[x](javascript:alert(1))")


# --- pages ------------------------------------------------------------------

def test_reference_pages_need_a_login_except_the_license(client, srd_loaded):
    for url in [reverse("rules:spell_list"), reverse("rules:feat_detail", args=["cleave"]),
                reverse("rules:domain_list")]:
        assert client.get(url).status_code == 302
    assert client.get(reverse("rules:license")).status_code == 200


def test_spell_pages_link_to_class_lists_and_domains(member_client, srd_loaded):
    response = member_client.get(reverse("rules:spell_detail", args=["cure-light-wounds"]))
    html = response.content.decode()
    assert reverse("rules:class_spells", args=["cleric"]) + "#level-1" in html
    assert reverse("rules:domain_detail", args=["healing"]) in html


def test_spell_list_filters_by_class_and_level(member_client, srd_loaded):
    response = member_client.get(reverse("rules:spell_list"), {"list": "wizard", "level": "3"})
    names = {row["spell"].slug for row in response.context["rows"]}
    assert "fireball" in names and "magic-missile" not in names


def test_class_page_shows_table_features_and_feats(member_client, srd_loaded):
    response = member_client.get(reverse("rules:class_detail", args=["barbarian"]))
    html = response.content.decode()
    assert response.context["rows"][19]["bab"] == "+20/+15/+10/+5"
    assert 'href="#rage-ex"' in html and 'id="rage-ex"' in html
    fighter = member_client.get(reverse("rules:class_detail", args=["fighter"]))
    feats = fighter.context["bonus_feats"][0]["feats"]
    assert len(feats) == 48


def test_class_spell_list_and_non_casters(member_client, srd_loaded):
    response = member_client.get(reverse("rules:class_spells", args=["paladin"]))
    assert [level for level, _spells in response.context["levels"]] == [1, 2, 3, 4]
    assert member_client.get(reverse("rules:class_spells", args=["fighter"])).status_code == 404


def test_feat_page_shows_what_it_leads_to(member_client, srd_loaded):
    response = member_client.get(reverse("rules:feat_detail", args=["power-attack"]))
    assert "cleave" in {feat.slug for feat in response.context["leads_to"]}
    assert "fighter" in {cls.slug for cls in response.context["granted_by"]}


def test_domain_page_lists_spells_and_deities(member_client, srd_loaded):
    response = member_client.get(reverse("rules:domain_detail", args=["war"]))
    assert [level for level, _spell in response.context["spells"]] == list(range(1, 10))
    assert set(response.context["deities"]) == set(Deity.objects.filter(domains__slug="war"))

"""The rules editor and the reset to the standard data (superadmin only)."""
import pytest
from django.test import Client
from django.urls import reverse

from rules.editor import KINDS
from rules.models import CharacterClass, ClassWeightRule, Deity, Feat, Race, Source, Spell
from rules.reset import ResetBlocked, extra_entries, reset_to_standard
from rules.usage import settlements_using
from world.models import Person, Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(client, django_user_model):
    user = django_user_model.objects.create_superuser(
        username="root", password="a-long-test-password-1")
    client.force_login(user)
    return client


def test_only_the_superadmin_may_edit(member_client, srd_loaded):
    url = reverse("rules:editor_index")
    assert member_client.get(url).status_code == 403
    assert member_client.get(reverse("rules:reset_confirm")).status_code == 403
    assert member_client.post(reverse("rules:reset_run")).status_code == 403
    assert Client().get(url).status_code == 302  # not logged in: to the login page


def test_every_kind_has_a_list_and_forms(admin_client, srd_loaded):
    for key, kind in KINDS.items():
        assert admin_client.get(reverse("rules:editor_list", args=[key])).status_code == 200
        assert admin_client.get(reverse("rules:editor_add", args=[key])).status_code == 200
        entry = kind.model.objects.first()
        response = admin_client.get(reverse("rules:editor_edit", args=[key, entry.pk]))
        assert response.status_code == 200


def _form_data(response):
    """The values of a bound edit form, as a browser would send them back."""
    form = response.context["form"]
    data = {}
    for name, field in form.fields.items():
        if field.disabled:
            continue
        value = form[name].value()  # JSON fields: already the JSON text
        if isinstance(value, bool):
            if value:
                data[name] = "on"
            continue
        if value is None:
            value = ""
        data[name] = value
    rules = response.context.get("rules")
    if rules is not None:
        data.update({
            "rules-TOTAL_FORMS": "0", "rules-INITIAL_FORMS": "0",
            "rules-MIN_NUM_FORMS": "0", "rules-MAX_NUM_FORMS": "1000",
        })
    return data


def test_editing_a_feat_saves_all_fields(admin_client, srd_loaded):
    feat = Feat.objects.get(slug="alertness")
    url = reverse("rules:editor_edit", args=["feats", feat.pk])
    data = _form_data(admin_client.get(url))
    data["benefit"] = "You notice everything."
    data["prerequisites"] = '[{"ability": "wis", "minimum": 13}]'
    response = admin_client.post(url, data)
    assert response.status_code == 302, response.context["form"].errors
    feat.refresh_from_db()
    assert feat.benefit == "You notice everything."
    assert feat.prerequisites == [{"ability": "wis", "minimum": 13}]
    assert feat.slug == "alertness"


def test_invalid_json_is_refused(admin_client, srd_loaded):
    spell = Spell.objects.get(slug="fireball")
    url = reverse("rules:editor_edit", args=["spells", spell.pk])
    data = _form_data(admin_client.get(url))
    data["class_levels"] = '{"wizard": 12}'  # spell levels go up to 9
    response = admin_client.post(url, data)
    assert response.status_code == 200
    assert "class_levels" in response.context["form"].errors


def test_spell_dice_and_feat_effects_are_edited_and_checked(admin_client, srd_loaded):
    spell = Spell.objects.get(slug="fireball")
    url = reverse("rules:editor_edit", args=["spells", spell.pk])
    data = _form_data(admin_client.get(url))
    data["rolls"] = '[{"label": "Fire damage", "dice": "min(CL,12)d6"}]'
    assert admin_client.post(url, data).status_code == 302
    spell.refresh_from_db()
    assert spell.rolls == [{"label": "Fire damage", "dice": "min(CL,12)d6"}]
    data["rolls"] = '[{"label": "Fire damage", "dice": "__import__(1)"}]'
    assert "rolls" in admin_client.post(url, data).context["form"].errors
    feat = Feat.objects.get(slug="spell-focus")
    url = reverse("rules:editor_edit", args=["feats", feat.pk])
    data = _form_data(admin_client.get(url))
    data["effects"] = '[{"target": "spell_dc", "bonus": 1, "type": "untyped", "spells": {"colour": "red"}}]'
    assert "effects" in admin_client.post(url, data).context["form"].errors


def test_adding_a_feat(admin_client, srd_loaded):
    url = reverse("rules:editor_add", args=["feats"])
    data = _form_data(admin_client.get(url))
    data.update({"name": "Keen Nose", "slug": "keen-nose", "benefit": "+2 on smelling.",
                 "source": str(Source.objects.get(abbreviation="HOUSE").pk),
                 "is_active": "on", "types": '["General"]', "prerequisites": "[]"})
    response = admin_client.post(url, data)
    assert response.status_code == 302, response.context["form"].errors
    assert Feat.objects.filter(slug="keen-nose").exists()


def test_a_used_entry_cannot_be_deleted(admin_client, srd_loaded, django_user_model):
    owner = django_user_model.objects.create_user(username="o", password="a-long-test-password-1")
    town = Settlement.objects.create(owner=owner, name="Usedby", population=100, seed=1)
    human = Race.objects.get(slug="human")
    commoner = CharacterClass.objects.get(slug="commoner")
    Person.objects.create(settlement=town, index=0, race=human, character_class=commoner, age=30,
                          feats=[{"slug": "alertness", "choice": None, "source": "level"}])
    alertness = Feat.objects.get(slug="alertness")
    assert settlements_using(alertness) == [town]
    assert settlements_using(Feat.objects.get(slug="dodge")) == []
    url = reverse("rules:editor_delete", args=["feats", alertness.pk])
    response = admin_client.post(url)
    assert response.status_code == 200 and response.context["used_by"] == [town]
    assert Feat.objects.filter(pk=alertness.pk).exists()
    dodge = Feat.objects.get(slug="dodge")
    admin_client.post(reverse("rules:editor_delete", args=["feats", dodge.pk]))
    assert not Feat.objects.filter(slug="dodge").exists()


def test_weight_rules_are_edited_with_their_class(admin_client, srd_loaded):
    fighter = CharacterClass.objects.get(slug="fighter")
    url = reverse("rules:editor_edit", args=["classes", fighter.pk])
    data = _form_data(admin_client.get(url))
    data.update({
        "rules-TOTAL_FORMS": "1", "rules-INITIAL_FORMS": "0",
        "rules-0-requires_tag": "", "rules-0-forbids_tag": "", "rules-0-boost_tag": "",
        "rules-0-parameter": "magic", "rules-0-strength": "2", "rules-0-note": "test",
    })
    existing = ClassWeightRule.objects.filter(character_class=fighter).count()
    response = admin_client.post(url, data)
    assert response.status_code == 302, (response.context["form"].errors,
                                         response.context["rules"].errors)
    assert ClassWeightRule.objects.filter(character_class=fighter).count() == existing + 1


def test_reset_restores_the_standard(srd_loaded):
    fireball = Spell.objects.get(slug="fireball")
    fireball.range = "Touch"
    fireball.is_active = False
    fireball.save()
    Feat.objects.get(slug="dodge").delete()
    Deity.objects.filter(slug="pelor").update(base_weight=1)
    house = Source.objects.get(abbreviation="HOUSE")
    Feat.objects.create(name="Keen Nose", slug="keen-nose", source=house)
    homebrew = Source.objects.create(name="Homebrew", abbreviation="HB")
    Spell.objects.create(name="Glitter", slug="glitter", source=homebrew)
    assert {e.slug for rows in extra_entries().values() for e in rows} == {"keen-nose", "glitter"}

    deleted = reset_to_standard()

    assert sum(deleted.values()) == 2
    fireball.refresh_from_db()
    assert fireball.range.startswith("Long") and fireball.is_active
    assert Feat.objects.filter(slug="dodge").exists()
    assert not Feat.objects.filter(slug="keen-nose").exists()
    assert not Source.objects.filter(abbreviation="HB").exists()
    assert Deity.objects.get(slug="pelor").base_weight > 1
    assert Spell.objects.count() == 616 and Feat.objects.count() == 110


def test_reset_is_refused_while_an_extra_is_used(srd_loaded, django_user_model):
    owner = django_user_model.objects.create_user(username="o", password="a-long-test-password-1")
    town = Settlement.objects.create(owner=owner, name="Homebrew town", population=100, seed=1)
    house = Source.objects.get(abbreviation="HOUSE")
    Feat.objects.create(name="Keen Nose", slug="keen-nose", source=house)
    Person.objects.create(settlement=town, index=0, race=Race.objects.get(slug="human"), age=30,
                          feats=[{"slug": "keen-nose", "choice": None, "source": "level"}])
    Spell.objects.filter(slug="fireball").update(range="Touch")
    with pytest.raises(ResetBlocked) as blocked:
        reset_to_standard()
    assert list(blocked.value.used.values()) == [[town]]
    assert Spell.objects.get(slug="fireball").range == "Touch"  # nothing changed


def test_the_reset_page(admin_client, srd_loaded):
    Feat.objects.create(name="Keen Nose", slug="keen-nose",
                        source=Source.objects.get(abbreviation="HOUSE"))
    response = admin_client.get(reverse("rules:reset_confirm"))
    assert "Keen Nose" in response.content.decode()
    response = admin_client.post(reverse("rules:reset_run"))
    assert response.status_code == 302
    assert not Feat.objects.filter(slug="keen-nose").exists()
    assert response.url == reverse("rules:editor_index")


def test_a_races_palette_is_edited_with_colour_pickers_and_checked(admin_client, srd_loaded):
    import json

    race = Race.objects.get(slug="dwarf")
    url = reverse("rules:editor_edit", args=["races", race.pk])
    page = admin_client.get(url)
    assert "data-palette" in page.content.decode() and "palette_editor.js" in page.content.decode()
    data = _form_data(page)
    palette = json.loads(data["palette"])
    palette["skin"] = [["#ffeedd", "milk-white"], ["#332211", "coal-dark"]]
    data["palette"] = json.dumps(palette)
    response = admin_client.post(url, data)
    assert response.status_code == 302, response.context["form"].errors
    race.refresh_from_db()
    assert race.palette["skin"][0] == ["#ffeedd", "milk-white"]
    assert "milk-white" in admin_client.get(reverse("rules:race_detail", args=["dwarf"])).content.decode()
    palette["hair"] = [["red", "red"]]  # not a colour
    data["palette"] = json.dumps(palette)
    response = admin_client.post(url, data)
    assert response.status_code == 200 and "palette" in response.context["form"].errors

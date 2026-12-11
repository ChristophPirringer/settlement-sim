"""Adding, editing and deleting from the catalog pages, and the help in the
editor forms (superadmin only)."""
import pytest
from django.urls import reverse

from rules.models import Domain, Race, RacialTrait, Source

from test_rules_editor import _form_data  # the editor tests' form helper

pytestmark = pytest.mark.django_db

CATALOG = [
    ("rules:race_list", "races"), ("rules:class_list", "classes"), ("rules:deity_list", "deities"),
    ("rules:domain_list", "domains"), ("rules:spell_list", "spells"), ("rules:feat_list", "feats"),
    ("rules:item_list", "items"),
    ("rules:personal_item_list", "personal-items"),
    ("rules:business_list", "businesses"),
]


@pytest.fixture
def admin_client(client, django_user_model):
    user = django_user_model.objects.create_superuser(
        username="root", password="a-long-test-password-1")
    client.force_login(user)
    return client


@pytest.mark.parametrize("page, kind", CATALOG)
def test_the_superadmin_sees_add_edit_and_delete_on_every_catalog_page(admin_client, srd_loaded, page, kind):
    html = admin_client.get(reverse(page)).content.decode()
    assert reverse("rules:editor_add", args=[kind]) + "?next=" in html
    assert f"/rules/editor/{kind}/" in html and "/delete/?next=" in html
    assert 'class="entry-actions"' in html


def test_members_see_no_editing_buttons(member_client, srd_loaded):
    for page, _kind in CATALOG:
        html = member_client.get(reverse(page)).content.decode()
        assert "entry-actions" not in html and "/rules/editor/" not in html


def test_saving_goes_back_to_the_catalog_page(admin_client, srd_loaded):
    domain = Domain.objects.get(slug="fire")
    url = reverse("rules:editor_edit", args=["domains", domain.pk])
    page = admin_client.get(url + "?next=/rules/domains/")
    data = _form_data(page)
    data["description"] = "Changed."
    data["next"] = "/rules/domains/"
    response = admin_client.post(url, data)
    assert response.status_code == 302 and response["Location"] == "/rules/domains/"


def test_next_must_stay_on_this_site(admin_client, srd_loaded):
    source = Source.objects.create(name="Scratch", abbreviation="SCR")
    url = reverse("rules:editor_delete", args=["sources", source.pk])
    response = admin_client.post(url, {"next": "https://evil.example/"})
    assert response.status_code == 302 and response["Location"] == reverse("rules:editor_list", args=["sources"])


def test_a_race_form_shows_its_traits_with_what_they_do(admin_client, srd_loaded):
    dwarf = Race.objects.get(slug="dwarf")
    html = admin_client.get(reverse("rules:editor_edit", args=["races", dwarf.pk])).content.decode()
    assert 'class="checklist"' in html
    ticked = [trait for trait in dwarf.traits.all() if trait.effects]
    assert ticked
    assert ticked[0].name in html and "racial bonus to" in html
    assert reverse("rules:editor_add", args=["traits"]) in html  # add a new trait
    # Traits other races have can be ticked too.
    other = RacialTrait.objects.exclude(races=dwarf).first()
    assert f'value="{other.pk}"' in html


def test_json_fields_explain_their_format_with_an_example(admin_client, srd_loaded):
    html = admin_client.get(reverse("rules:editor_add", args=["classes"])).content.decode()
    assert "Format and example" in html
    assert "spells_per_day" in html and "Example from" in html
    item = admin_client.get(reverse("rules:editor_add", args=["items"])).content.decode()
    assert "damage_medium" in item

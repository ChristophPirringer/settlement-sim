"""The ability method: one rules setting for every settlement, set by the
superadmin in the rules editor (it was each user's setting before)."""
import pytest
from django.urls import reverse

from engine.abilities import METHODS
from rules.models import AbilityMethod, RulesSettings

pytestmark = pytest.mark.django_db

FORM = {"resource_price_strength": 100, "inhabitants_per_district": 3000, "street_minimum": 3, "ability_method": "npc_array"}


@pytest.fixture
def admin_client(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser(username="root",
                                                                  password="a-long-test-password-1"))
    return client


def test_the_model_choices_match_the_engine():
    assert set(AbilityMethod.values) == set(METHODS)


def test_the_default_is_the_npc_array():
    assert RulesSettings.current().ability_method == "npc_array"


def test_the_superadmin_sets_it_in_the_rules_editor(admin_client):
    url = reverse("rules:settings_edit")
    assert "How ability scores are generated" in admin_client.get(url).content.decode()
    assert admin_client.post(url, {**FORM, "ability_method": "4d6"}).status_code == 302
    assert RulesSettings.current().ability_method == "4d6"
    response = admin_client.post(url, {**FORM, "ability_method": "99d6"})
    assert response.status_code == 200 and "ability_method" in response.context["form"].errors
    assert RulesSettings.current().ability_method == "4d6"


def test_members_cannot_change_it_and_have_no_settings_page(member_client):
    assert member_client.get(reverse("rules:settings_edit")).status_code == 403
    assert member_client.get("/settings/").status_code == 404
    assert "Settings" not in member_client.get(reverse("world:settlement_list")).content.decode()

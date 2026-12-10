import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import AbilityMethod, UserSettings, ability_method_for
from engine.abilities import METHODS

pytestmark = pytest.mark.django_db


@pytest.fixture
def member(member_client, django_user_model):
    # member_client creates the "member" user; depending on it makes this
    # fixture work on its own, whatever order a test lists its fixtures in.
    return django_user_model.objects.get(username="member")


def test_the_settings_page_requires_login(client):
    response = client.get(reverse("accounts:settings"))

    assert response.status_code == 302
    assert "/accounts/login/" in response["Location"]


def test_the_settings_page_shows_the_default_method(member_client):
    response = member_client.get(reverse("accounts:settings"))

    assert response.status_code == 200
    assert response.context["form"]["ability_method"].value() == "npc_array"


def test_saving_changes_the_method(member_client, member):
    response = member_client.post(reverse("accounts:settings"), {"ability_method": "4d6"})

    assert response.status_code == 302
    assert response["Location"] == reverse("accounts:settings")
    assert ability_method_for(member) == "4d6"


def test_an_unknown_method_is_rejected(member_client, member):
    response = member_client.post(reverse("accounts:settings"), {"ability_method": "99d6"})

    assert response.status_code == 200
    assert "ability_method" in response.context["form"].errors
    assert ability_method_for(member) == "npc_array"


def test_every_user_has_their_own_settings(member_client, member, django_user_model):
    member_client.post(reverse("accounts:settings"), {"ability_method": "3d6"})
    other = django_user_model.objects.create_user(
        username="other", password="a-long-test-password-1")

    assert ability_method_for(member) == "3d6"
    assert ability_method_for(other) == "npc_array"


def test_the_model_choices_match_the_engine():
    assert set(AbilityMethod.values) == set(METHODS)


def test_a_user_who_never_visited_gets_the_default_and_no_row(member):
    assert ability_method_for(member) == "npc_array"
    assert UserSettings.objects.count() == 0


def test_settings_are_deleted_with_the_user(member):
    UserSettings.objects.create(user=member, ability_method="3d6")

    member.delete()

    assert UserSettings.objects.count() == 0
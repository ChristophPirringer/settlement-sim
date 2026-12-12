import pytest
from django.core.management import call_command
from django.urls import reverse

from rules.models import Race

pytestmark = pytest.mark.django_db


@pytest.fixture
def member_client(client, django_user_model):
    """A fake browser logged in as an ordinary (non-staff) user."""
    user = django_user_model.objects.create_user(
        username="member", password="a-long-test-password-1"
    )
    client.force_login(user)
    return client


def test_catalog_pages_require_login(client, srd_loaded):
    urls = [
        reverse("rules:race_list"),
        reverse("rules:race_detail", args=["human"]),
        reverse("rules:class_list"),
        reverse("rules:class_detail", args=["fighter"]),
        reverse("rules:familiar_list"),
        reverse("rules:personality_list"),
        reverse("rules:guild_list"),
        reverse("rules:role_list"),
        reverse("rules:resource_list"),
    ]
    for url in urls:
        response = client.get(url)
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]


def test_race_list_shows_active_races_only(member_client, srd_loaded):
    Race.objects.filter(slug="elf").update(is_active=False)

    response = member_client.get(reverse("rules:race_list"))

    # Compare the exact list of slugs the view passed to the template.
    # A text search for "Elf" would also match "Half-Elf".
    slugs = [race.slug for race in response.context["races"]]
    assert "human" in slugs
    assert "elf" not in slugs
    assert "half-elf" in slugs  # the Half-Elf must stay visible


def test_race_detail_shows_ability_adjustments(member_client, srd_loaded):
    response = member_client.get(reverse("rules:race_detail", args=["half-orc"]))

    assert response.status_code == 200
    assert response.context["race"].str_mod == 2  # "context" is what the view passed in
    assert "+2" in response.content.decode()


def test_unknown_race_returns_404(member_client, srd_loaded):
    response = member_client.get(reverse("rules:race_detail", args=["no-such-race"]))
    assert response.status_code == 404


def test_class_list_has_npc_and_pc_groups(member_client, srd_loaded):
    html = member_client.get(reverse("rules:class_list")).content.decode()

    assert "NPC class" in html
    assert "PC class" in html
    assert "Commoner" in html and "Wizard" in html


def test_class_detail_uses_the_engine(member_client, srd_loaded):
    response = member_client.get(reverse("rules:class_detail", args=["fighter"]))
    rows = response.context["rows"]

    assert len(rows) == 20
    assert rows[19]["bab"] == "+20/+15/+10/+5"  # Fighter, level 20: full progression, extra attacks
    assert rows[0]["fort"] == 2        # good save at level 1
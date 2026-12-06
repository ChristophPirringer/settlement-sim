import pytest
from django.urls import reverse

from rules.models import Deity

pytestmark = pytest.mark.django_db


def test_deity_pages_require_login(client, srd_loaded):
    for url in [
        reverse("rules:deity_list"),
        reverse("rules:deity_detail", args=["pelor"]),
    ]:
        response = client.get(url)
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]


def test_deity_list_groups_by_rank_in_order(member_client, srd_loaded):
    response = member_client.get(reverse("rules:deity_list"))

    labels = [label for label, deities in response.context["groups"]]
    assert labels == [
        "Greater deity", "Intermediate deity", "Lesser deity", "Demigod", "Demon lord",
    ]


def test_deity_list_hides_inactive_deities(member_client, srd_loaded):
    Deity.objects.filter(slug="pelor").update(is_active=False)

    response = member_client.get(reverse("rules:deity_list"))

    # Compare exact slugs from the context, not words in the page text.
    slugs = [d.slug for label, deities in response.context["groups"] for d in deities]
    assert "pelor" not in slugs
    assert "heironeous" in slugs


def test_deity_detail_shows_domains_and_worship_style(member_client, srd_loaded):
    heironeous = member_client.get(reverse("rules:deity_detail", args=["heironeous"]))
    assert heironeous.context["deity"].domains.count() == 8

    lolth = member_client.get(reverse("rules:deity_detail", args=["lolth"]))
    assert "Underground only" in lolth.content.decode()


def test_unknown_deity_returns_404(member_client, srd_loaded):
    response = member_client.get(reverse("rules:deity_detail", args=["no-such-god"]))
    assert response.status_code == 404
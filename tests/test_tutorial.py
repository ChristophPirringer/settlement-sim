"""The tutorial: its pages, who may read them, and its screenshots."""
import json
import re

import pytest
from django.urls import reverse

from core import tutorial
from core.tutorial import SHOT_DIR, SHOTS


@pytest.mark.django_db
def test_only_members_read_the_tutorial(client):
    for url in (reverse("core:tutorial"), reverse("core:tutorial_chapter", args=["spells"])):
        response = client.get(url)
        assert response.status_code == 302 and "/accounts/login/" in response["Location"]


@pytest.mark.django_db
def test_the_header_and_the_contents_lead_to_every_chapter(member_client):
    page = member_client.get(reverse("core:tutorial")).content.decode()
    assert f'href="{reverse("core:tutorial")}"' in page  # the header link
    for slug, *_rest in tutorial.CHAPTERS:
        assert reverse("core:tutorial_chapter", args=[slug]) in page


@pytest.mark.django_db
def test_every_picture_has_a_line_in_its_legend_for_each_number(member_client):
    shown = set()
    for slug, *_rest in tutorial.CHAPTERS:
        page = member_client.get(reverse("core:tutorial_chapter", args=[slug])).content.decode()
        numbers = []
        for part in page.split('<div class="shot-frame"')[1:]:
            frame, after = part.split("</div>", 1)
            shown.update(re.findall(r'static/tutorial/([\w-]+)\.webp', frame))
            marks = [int(n) for n in re.findall(r'data-mark="(\d+)"', frame)]
            legend = after[after.index('<ol class="shot-legend"'):after.index("</ol>")]
            first = int(re.search(r'start="(\d+)"', legend)[1])
            assert len(marks) == legend.count("<li>") and marks[:1] == [first], slug
            numbers += marks
        # The numbers run on through the chapter, from 1 without a gap.
        assert numbers == list(range(1, len(numbers) + 1)), slug
    assert shown == set(SHOTS)  # every shot is used, and only those


def test_the_pictures_were_taken_again_after_a_change():
    """Run manage.py tutorial_shots when this fails."""
    taken = json.loads((SHOT_DIR / "shots.json").read_text(encoding="utf-8"))
    assert set(taken) == set(SHOTS)
    for name, spec in SHOTS.items():
        assert (SHOT_DIR / f"{name}.webp").exists(), name
        assert [mark[0] for mark in taken[name]["marks"]] == [mark[0] for mark in spec["marks"]], name


@pytest.mark.django_db
def test_superadmin_chapters_are_hidden_from_everyone_else(member_client, django_user_model, client, monkeypatch):
    monkeypatch.setattr(tutorial, "CHAPTERS", tuple(
        (slug, title, group, about, slug == "spells") for slug, title, group, about, _only in tutorial.CHAPTERS))
    url = reverse("core:tutorial_chapter", args=["spells"])
    assert member_client.get(url).status_code == 404
    assert url not in member_client.get(reverse("core:tutorial")).content.decode()
    admin = django_user_model.objects.create_superuser("chief", "chief@example.com", "pw-chief-123")
    client.force_login(admin)
    assert client.get(url).status_code == 200
    assert client.get(reverse("core:tutorial_chapter", args=["no-such-chapter"])).status_code == 404


@pytest.mark.django_db
def test_pages_with_a_chapter_link_to_it(member_client, srd_loaded):
    page = member_client.get(reverse("rules:spell_list")).content.decode()
    assert f'class="help-link no-print" href="{reverse("core:tutorial_chapter", args=["spells"])}"' in page
    page = member_client.get(reverse("world:settlement_create")).content.decode()
    assert reverse("core:tutorial_chapter", args=["new-settlement"]) in page

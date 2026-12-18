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
    for slug, _title, _group, _about, superadmin_only in tutorial.CHAPTERS:
        assert (reverse("core:tutorial_chapter", args=[slug]) in page) != superadmin_only


@pytest.fixture
def chief_client(client, django_user_model):
    """A browser logged in as the superadmin, who may read every chapter."""
    client.force_login(django_user_model.objects.create_superuser("chief", "chief@example.com", "pw-chief-123"))
    return client


@pytest.mark.django_db
def test_every_picture_has_a_line_in_its_legend_for_each_number(chief_client):
    shown = set()
    for slug, *_rest in tutorial.CHAPTERS:
        page = chief_client.get(reverse("core:tutorial_chapter", args=[slug])).content.decode()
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
        # Every number is on its picture, not beyond its edge.
        for number, left, top in taken[name]["marks"]:
            assert 0 <= left <= 100 and 0 <= top <= 100, (name, number)


def test_every_chapter_belongs_to_a_group_and_has_its_own_shots():
    slugs = [slug for slug, *_rest in tutorial.CHAPTERS]
    assert {group for _slug, _title, group, _about, _only in tutorial.CHAPTERS} == set(tutorial.GROUPS)
    for name in SHOTS:  # a shot's name starts with exactly one chapter's slug
        assert len([slug for slug in slugs if name.startswith(slug + "-")]) == 1, name


@pytest.mark.django_db
def test_the_rules_editor_chapter_is_for_the_superadmin_only(member_client, django_user_model):
    client = member_client
    url = reverse("core:tutorial_chapter", args=["editor"])
    assert client.get(url).status_code == 404
    assert url not in client.get(reverse("core:tutorial")).content.decode()
    staff = django_user_model.objects.create_user("staff", password="pw-staff-12345", is_staff=True)
    client.force_login(staff)  # staff are not superadmins
    assert client.get(url).status_code == 404
    client.force_login(django_user_model.objects.create_superuser("chief", "chief@example.com", "pw-chief-123"))
    assert client.get(url).status_code == 200
    assert url in client.get(reverse("core:tutorial")).content.decode()
    assert client.get(reverse("core:tutorial_chapter", args=["no-such-chapter"])).status_code == 404


@pytest.mark.django_db
def test_pages_with_a_chapter_link_to_it(member_client, srd_loaded):
    for url, slug in ((reverse("rules:spell_list"), "spells"), (reverse("world:settlement_create"), "new-settlement"),
                      (reverse("world:settlement_list"), "settlement"), (reverse("rules:race_list"), "reference"),
                      (reverse("world:all_marks"), "bookmarks"), (reverse("world:library"), "library")):
        page = member_client.get(url).content.decode()
        assert f'class="help-link no-print" href="{reverse("core:tutorial_chapter", args=[slug])}"' in page, url


@pytest.fixture
def small_example(monkeypatch):
    """The example town at a size the tests can afford."""
    monkeypatch.setattr(tutorial, "EXAMPLE", {**tutorial.EXAMPLE, "population": 80})


@pytest.mark.django_db
def test_the_example_town_is_made_once_for_each_user(member_client, small_example, srd_loaded, django_user_model):
    from world.models import Settlement
    url = reverse("core:tutorial_example")
    assert member_client.get(url).status_code == 405  # only by POST
    response = member_client.post(url, {"to": "people"})
    town = Settlement.objects.get(owner__username="member", example=True)
    assert response.status_code == 302 and response["Location"] == reverse("world:person_list", args=[town.pk])
    assert town.people.exists() and town.name == "Millbrook"
    person = tutorial.example_person(town)
    response = member_client.post(url, {"to": "person"})
    assert response["Location"] == reverse("world:person_detail", args=[town.pk, person.number])
    assert Settlement.objects.filter(example=True).count() == 1  # the same town again
    # The page says what it is.
    assert "example town of the" in member_client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    # Another user gets a copy of their own.
    other = django_user_model.objects.create_user("other", password="pw-other-12345")
    member_client.force_login(other)
    member_client.post(url, {"to": "settlement"})
    assert Settlement.objects.filter(example=True).count() == 2
    assert Settlement.objects.get(owner=other, example=True).pk != town.pk


@pytest.mark.django_db
def test_the_example_town_takes_only_known_pages(member_client, small_example, srd_loaded):
    from django.test import Client
    from world.models import Settlement
    url = reverse("core:tutorial_example")
    assert member_client.post(url, {"to": "../admin"}).status_code == 404
    assert not Settlement.objects.exists()  # nothing was made for it
    response = Client().post(url, {"to": "settlement"})  # not logged in
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]
    assert not Settlement.objects.exists()

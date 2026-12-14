import pytest
from django.test import Client
from django.urls import reverse

from rules.models import Race
from world.models import Person, Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1")


@pytest.fixture
def owner_client(owner):
    client = Client()
    client.force_login(owner)
    return client


@pytest.fixture
def other_client(django_user_model):
    user = django_user_model.objects.create_user(
        username="intruder", password="a-long-test-password-1")
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def town(owner, srd_loaded):
    settlement = Settlement.objects.create(
        owner=owner, name="Oakford", population=120, seed=5)
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    return settlement


def test_the_new_pages_require_login(client, town):
    for url in (
        reverse("world:person_list", args=[town.pk]),
        reverse("world:people_generate", args=[town.pk]),
    ):
        response = client.get(url)
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]


def test_generating_needs_post(owner_client, town):
    response = owner_client.get(reverse("world:people_generate", args=[town.pk]))

    assert response.status_code == 405
    assert town.people.count() == 0


def test_generating_creates_the_people_and_shows_the_list(owner_client, town):
    response = owner_client.post(reverse("world:people_generate", args=[town.pk]))

    assert response.status_code == 302
    assert response["Location"] == reverse("world:person_list", args=[town.pk])
    assert town.people.count() == 120


def test_other_users_can_neither_generate_nor_view(other_client, town):
    assert other_client.post(reverse("world:people_generate", args=[town.pk])).status_code == 404
    assert other_client.get(reverse("world:person_list", args=[town.pk])).status_code == 404
    assert town.people.count() == 0


def test_the_list_is_paginated_by_fifty(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    url = reverse("world:person_list", args=[town.pk])

    sizes = [len(owner_client.get(f"{url}?page={n}").context["page"].object_list) for n in (1, 2, 3)]

    assert sizes == [50, 50, 20]


def test_bad_page_numbers_do_not_crash(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    url = reverse("world:person_list", args=[town.pk])

    assert owner_client.get(f"{url}?page=abc").status_code == 200
    assert owner_client.get(f"{url}?page=999").status_code == 200
    assert owner_client.get(f"{url}?page=-3").status_code == 200


def test_the_summaries_add_up_to_the_population(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    for key in ("race_summary", "age_summary", "sex_summary"):
        assert sum(row[-1] for row in context[key]) == 120


def test_the_detail_page_shows_the_people_status(owner_client, town):
    url = reverse("world:settlement_detail", args=[town.pk])
    assert owner_client.get(url).context["people_status"] == "none"
    assert owner_client.get(url).context["can_generate"] is True

    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    context = owner_client.get(url).context
    assert context["people_status"] == "current"
    assert context["people_count"] == 120


def test_a_too_large_settlement_cannot_be_generated(owner_client, town):
    from world.generation import GENERATION_MAX

    town.population = GENERATION_MAX + 1
    town.save()

    response = owner_client.post(reverse("world:people_generate", args=[town.pk]))

    assert response.status_code == 302
    assert response["Location"] == reverse("world:settlement_detail", args=[town.pk])
    assert Person.objects.count() == 0


def test_a_settlement_without_a_dominant_race_cannot_be_generated(owner_client, town):
    town.dominant_races.clear()

    response = owner_client.post(reverse("world:people_generate", args=[town.pk]))

    assert response["Location"] == reverse("world:settlement_detail", args=[town.pk])
    assert Person.objects.count() == 0

def test_the_people_list_shows_names(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    first = town.people.first()

    html = owner_client.get(reverse("world:person_list", args=[town.pk])).content.decode()

    assert first.given_name in html
    assert first.family_name in html

def test_the_class_and_level_summaries_add_up(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    context = owner_client.get(reverse("world:person_list", args=[town.pk])).context

    assert sum(row[-1] for row in context["class_summary"]) == 120
    assert sum(count for _, count in context["level_summary"]) == 120


def test_the_people_list_shows_classes_and_levels(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    first = town.people.select_related("character_class").first()

    html = owner_client.get(reverse("world:person_list", args=[town.pk])).content.decode()

    assert first.character_class.name in html

def test_the_people_list_has_only_the_short_columns(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    response = owner_client.get(reverse("world:person_list", args=[town.pk]))

    assert [key for key, _label, _link in response.context["columns"]] == [
        "name", "race", "class", "level", "age", "profession"]
    assert ">Inhabitants<" in response.content.decode()
    assert ">AC<" not in response.content.decode()


@pytest.mark.parametrize("sort, key", [
    ("age", lambda p: p.age),
    ("-age", lambda p: -p.age),
    ("race", lambda p: p.race.name),
    ("name", lambda p: (p.given_name, p.family_name)),
    ("level", lambda p: (p.level, p.character_class.name)),
])
def test_the_people_list_sorts_across_all_pages(owner_client, town, sort, key):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    url = reverse("world:person_list", args=[town.pk])

    people = []
    for page in (1, 2, 3):
        people += owner_client.get(f"{url}?sort={sort}&page={page}").context["page"].object_list

    assert len(people) == 120
    assert [key(p) for p in people] == sorted(key(p) for p in people)


def test_a_sorted_heading_links_to_the_reverse_and_pages_keep_the_sort(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    url = reverse("world:person_list", args=[town.pk])

    response = owner_client.get(f"{url}?sort=age")
    html = response.content.decode()

    assert dict((key, link) for key, _label, link in response.context["columns"])["age"] == "-age"
    assert 'aria-sort="ascending"' in html
    assert "page=2&amp;sort=age" in html


def test_people_without_a_class_or_profession_sort_last(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    town.people.filter(index=0).update(character_class=None, profession=None)
    url = reverse("world:person_list", args=[town.pk])

    for sort, field in (("class", "character_class_id"), ("-class", "character_class_id"),
                        ("profession", "profession_id"), ("-profession", "profession_id")):
        people = []
        for page in (1, 2, 3):
            people += owner_client.get(f"{url}?sort={sort}&page={page}").context["page"].object_list
        empty = [getattr(p, field) is None for p in people]
        # All the empty ones at the end, whichever way it sorts.
        assert empty == sorted(empty) and empty[-1]


def test_an_unknown_sort_is_ignored(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    response = owner_client.get(reverse("world:person_list", args=[town.pk]) + "?sort=password")

    assert response.status_code == 200
    assert response.context["sort"] == ""
    assert response.context["page"].object_list[0].index == 0


def test_families_couples_and_work_are_summary_tables(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))

    response = owner_client.get(reverse("world:person_list", args=[town.pk]))
    html = response.content.decode()
    grid = html[html.index('class="summary-grid"'):html.index("</div>", html.index('class="summary-grid"'))]

    assert ">Marital status<" in grid and ">Families<" in grid
    assert grid.index(">Marital status<") < grid.index(">Families<") < grid.index(">Couples<") < grid.index(">Work<")
    # Deities are shown on the settlement page, not again here.
    assert ">Deity<" not in grid
    assert f'<td class="number">{response.context["work_stats"]["at_business"]} <span' in grid
    stats = response.context["family_stats"]
    assert f'<td class="number">{stats["with_parent_here"]} <span' in grid


def test_an_elf_lists_its_racial_weapon_proficiencies_with_the_feats(srd_loaded):
    from rules.models import Race
    from world.views import feat_rows

    rows = feat_rows([], Race.objects.get(slug="elf"))
    assert [(r["slug"], r["choice"]) for r in rows][:2] == [("martial-weapon-proficiency", "longsword"),
                                                            ("martial-weapon-proficiency", "rapier")]
    assert len(rows) == 4 and all(r["source"] == "racial bonus feat" and r["feat"] for r in rows)
    assert feat_rows([], Race.objects.get(slug="human")) == []


def test_the_more_than_one_class_number_links_to_those_people(owner_client, town):
    owner_client.post(reverse("world:people_generate", args=[town.pk]))
    person = town.people.exclude(character_class=None).first()
    Person.objects.filter(pk=person.pk).update(
        class_levels=[{"class": "fighter", "levels": 1}, {"class": "rogue", "levels": 1}])
    expected = sum(len(path) > 1 for path in town.people.values_list("class_levels", flat=True))

    url = reverse("world:person_list", args=[town.pk])
    response = owner_client.get(url)
    assert response.context["multiclass_count"] == expected
    assert f'<a href="?classes=multi#inhabitants">{expected}</a>' in response.content.decode()

    listed = owner_client.get(url, {"classes": "multi"})
    assert listed.context["page"].paginator.count == expected
    assert person in listed.context["page"].object_list or expected > 50
    assert ("Classes", "More than one class") in [(str(a), str(b)) for a, b in listed.context["filter_labels"]]

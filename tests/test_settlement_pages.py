import pytest
from django.test import Client
from django.urls import reverse

from engine.parameters import PARAMETERS
from rules.models import Race
from world.models import Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def human(db):
    """autouse: the Human race (from the session's rules data), because a
    settlement form requires at least one dominant race."""
    return Race.objects.get(slug="human")


def valid_data(**overrides):
    """The form data a browser would send for a valid settlement."""
    human = Race.objects.get(slug="human")
    data = {
        "name": "Oakford",
        "population": 1500,
        "seed": 12345,
        "dominant_races": [human.pk],
        "tags_terrain": ["forest"],
    }
    data.update({f"param_{name}": 50 for name in PARAMETERS})
    data.update(overrides)
    return data


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1"
    )


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(
        username="intruder", password="a-long-test-password-1"
    )


@pytest.fixture
def owner_client(owner):
    client = Client()
    client.force_login(owner)
    return client


@pytest.fixture
def other_client(other_user):
    client = Client()
    client.force_login(other_user)
    return client


@pytest.fixture
def town(owner):
    return Settlement.objects.create(owner=owner, name="Oakford", population=1500)


def test_all_pages_require_login(client, town):
    urls = [
        reverse("world:settlement_list"),
        reverse("world:settlement_create"),
        reverse("world:settlement_detail", args=[town.pk]),
        reverse("world:settlement_edit", args=[town.pk]),
        reverse("world:settlement_delete", args=[town.pk]),
    ]
    for url in urls:
        response = client.get(url)
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]


def test_create_saves_the_inputs_and_the_owner(owner_client, owner):
    response = owner_client.post(
        reverse("world:settlement_create"), valid_data(param_militarization=80)
    )

    town = Settlement.objects.get()
    assert response.status_code == 302
    assert response["Location"] == reverse("world:settlement_detail", args=[town.pk])
    assert town.owner == owner
    assert town.seed == 12345
    assert town.parameters["militarization"] == 80
    assert town.tags == ["forest"]


def test_names_are_tidied_but_capitalization_is_kept(owner_client):
    owner_client.post(
        reverse("world:settlement_create"),
        valid_data(name="  McClannach \t  on   Sea  "),
    )

    assert Settlement.objects.get().name == "McClannach on Sea"


def test_duplicate_names_are_rejected_ignoring_case_and_spaces(owner_client, town):
    response = owner_client.post(
        reverse("world:settlement_create"), valid_data(name=" oakford ")
    )

    assert response.status_code == 200  # the form is shown again
    assert "name" in response.context["form"].errors
    assert Settlement.objects.count() == 1


def test_another_user_may_use_the_same_name(other_client, town):
    response = other_client.post(reverse("world:settlement_create"), valid_data())

    assert response.status_code == 302
    assert Settlement.objects.count() == 2


@pytest.mark.parametrize("bad_name", ["12345", "Oak\x07ford", "   "])
def test_unusable_names_are_rejected(owner_client, bad_name):
    response = owner_client.post(
        reverse("world:settlement_create"), valid_data(name=bad_name)
    )

    assert response.status_code == 200
    assert "name" in response.context["form"].errors
    assert Settlement.objects.count() == 0


@pytest.mark.parametrize("field, value", [
    ("population", 5),
    ("population", 3_000_000),
    ("seed", 2**31),
    ("param_wealth", 101),
    ("param_wealth", -1),
    ("tags_terrain", ["swampy"]),
    ("tags_climate", "balmy"),
])
def test_out_of_range_or_tampered_values_are_rejected(owner_client, field, value):
    response = owner_client.post(
        reverse("world:settlement_create"), valid_data(**{field: value})
    )

    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert Settlement.objects.count() == 0


def test_html_in_a_name_is_shown_as_text(owner_client):
    owner_client.post(
        reverse("world:settlement_create"),
        valid_data(name="<script>alert(1)</script>"),
    )
    town = Settlement.objects.get()

    for url in (
        reverse("world:settlement_detail", args=[town.pk]),
        reverse("world:settlement_list"),
    ):
        html = owner_client.get(url).content.decode()
        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;" in html


def test_users_cannot_see_or_change_someone_elses_settlement(other_client, town):
    for name in ("settlement_detail", "settlement_edit", "settlement_delete"):
        url = reverse(f"world:{name}", args=[town.pk])
        assert other_client.get(url).status_code == 404

    edit_url = reverse("world:settlement_edit", args=[town.pk])
    delete_url = reverse("world:settlement_delete", args=[town.pk])
    assert other_client.post(edit_url, valid_data(name="Hijacked")).status_code == 404
    assert other_client.post(delete_url).status_code == 404

    town.refresh_from_db()  # still there, still unchanged
    assert town.name == "Oakford"


def test_list_has_edit_and_delete_buttons(owner_client, town):
    html = owner_client.get(reverse("world:settlement_list")).content.decode()
    assert reverse("world:settlement_edit", args=[town.pk]) in html
    assert reverse("world:settlement_delete", args=[town.pk]) in html


def test_list_shows_only_own_settlements(owner_client, town, other_user):
    Settlement.objects.create(owner=other_user, name="Hidden Hold", population=300)

    response = owner_client.get(reverse("world:settlement_list"))

    assert [s.pk for s in response.context["settlements"]] == [town.pk]
    assert "Hidden Hold" not in response.content.decode()


def test_post_without_csrf_token_is_rejected(owner):
    strict = Client(enforce_csrf_checks=True)  # the normal test client skips this check
    strict.force_login(owner)

    response = strict.post(reverse("world:settlement_create"), valid_data())

    assert response.status_code == 403
    assert Settlement.objects.count() == 0


def test_edit_updates_the_settlement(owner_client, town):
    response = owner_client.post(
        reverse("world:settlement_edit", args=[town.pk]),
        valid_data(name="Oakford Reborn", param_wealth=20),
    )

    town.refresh_from_db()
    assert response.status_code == 302
    assert town.name == "Oakford Reborn"
    assert town.parameters["wealth"] == 20


def test_edit_form_shows_the_saved_slider_values(owner_client, town):
    town.parameters = {"wealth": 20}
    town.save()

    response = owner_client.get(reverse("world:settlement_edit", args=[town.pk]))

    assert response.context["form"]["param_wealth"].value() == 20


def test_saving_with_an_unchanged_name_is_not_a_duplicate(owner_client, town):
    response = owner_client.post(
        reverse("world:settlement_edit", args=[town.pk]), valid_data()  # name is "Oakford"
    )

    assert response.status_code == 302


def test_delete_needs_a_confirmed_post(owner_client, town):
    url = reverse("world:settlement_delete", args=[town.pk])

    assert owner_client.get(url).status_code == 200  # only asks for confirmation
    assert Settlement.objects.count() == 1

    assert owner_client.post(url).status_code == 302
    assert Settlement.objects.count() == 0


def test_detail_preview_reacts_to_the_sliders(owner_client, owner, srd_loaded):
    warlike = Settlement.objects.create(
        owner=owner, name="Fort", population=500, parameters={"militarization": 100})
    peaceful = Settlement.objects.create(
        owner=owner, name="Meadow", population=500, parameters={"militarization": 0})

    def warrior_share(settlement):
        response = owner_client.get(reverse("world:settlement_detail", args=[settlement.pk]))
        return next(r["share"] for r in response.context["class_rows"] if r["slug"] == "warrior")

    assert warrior_share(warlike) > warrior_share(peaceful)


def test_detail_preview_rules_out_underground_gods_on_the_surface(owner_client, owner, srd_loaded):
    surface = Settlement.objects.create(owner=owner, name="Hilltop", population=500)
    cave = Settlement.objects.create(
        owner=owner, name="Deepdelve", population=500, tags=["underground"])

    def excluded(settlement):
        response = owner_client.get(reverse("world:settlement_detail", args=[settlement.pk]))
        return response.context["excluded_deities"]

    assert excluded(surface) == 6
    assert excluded(cave) == 0


def test_detail_counts_add_up_to_the_population(owner_client, owner, srd_loaded):
    town = Settlement.objects.create(
        owner=owner, name="Oakford", population=423, parameters={"religiosity": 80}
    )

    response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))
    context = response.context

    assert sum(row["count"] for row in context["class_rows"]) == 423
    # Followers and non-followers together are everybody.
    assert context["deity_total"] + context["unaffiliated"] == 423
    assert sum(row["count"] for row in context["deity_rows"]) == context["deity_total"]


def test_more_religious_settlements_have_more_followers(owner_client, owner, srd_loaded):
    devout = Settlement.objects.create(
        owner=owner, name="Abbey", population=1000, parameters={"religiosity": 100})
    secular = Settlement.objects.create(
        owner=owner, name="Market", population=1000, parameters={"religiosity": 0})

    def followers(settlement):
        response = owner_client.get(reverse("world:settlement_detail", args=[settlement.pk]))
        return response.context["deity_total"]

    assert followers(devout) == 1000
    assert followers(secular) == 200


def test_detail_page_works_before_any_rules_are_loaded(owner_client, owner, empty_rules):
    """A fresh install has no classes or deities until load_srd runs.
    The page must show its 'nothing loaded' messages instead of crashing."""
    town = Settlement.objects.create(owner=owner, name="Oakford", population=500)

    response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))

    assert response.status_code == 200
    assert response.context["class_rows"] == []
    assert response.context["deity_rows"] == []


def test_create_saves_the_dominant_races(owner_client, human):
    owner_client.post(reverse("world:settlement_create"), valid_data())

    assert list(Settlement.objects.get().dominant_races.all()) == [human]


def test_at_least_one_dominant_race_is_required(owner_client):
    response = owner_client.post(
        reverse("world:settlement_create"), valid_data(dominant_races=[])
    )

    assert response.status_code == 200
    assert "dominant_races" in response.context["form"].errors
    assert Settlement.objects.count() == 0


def test_unknown_or_inactive_races_cannot_be_chosen(owner_client, human):
    ghost = Race.objects.create(
        name="Ghost", slug="ghost", source=human.source, is_active=False
    )

    for bad_choice in ([ghost.pk], [999_999]):
        response = owner_client.post(
            reverse("world:settlement_create"), valid_data(dominant_races=bad_choice)
        )

        assert response.status_code == 200
        assert "dominant_races" in response.context["form"].errors
    assert Settlement.objects.count() == 0


def test_race_preview_adds_up_and_follows_homogeneity(owner_client, owner, srd_loaded):
    elf = Race.objects.get(slug="elf")

    def elves(homogeneity):
        town = Settlement.objects.create(
            owner=owner, name=f"Town {homogeneity}", population=1000,
            parameters={"homogeneity": homogeneity},
        )
        town.dominant_races.add(elf)
        response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))
        rows = response.context["race_rows"]
        assert sum(row["count"] for row in rows) == 1000  # everybody has a race
        return next(row["count"] for row in rows if row["slug"] == "elf")

    assert elves(100) > elves(50) > elves(0)


def test_detail_page_without_a_dominant_race_has_no_race_rows(owner_client, owner, srd_loaded):
    town = Settlement.objects.create(owner=owner, name="Old Town", population=500)

    response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))

    assert response.status_code == 200
    assert response.context["race_rows"] == []


def test_the_same_seed_always_gives_the_same_races(owner_client, owner, srd_loaded):
    town = Settlement.objects.create(owner=owner, name="Hamlet", population=30, seed=7)
    town.dominant_races.add(Race.objects.get(slug="human"))
    url = reverse("world:settlement_detail", args=[town.pk])

    first = owner_client.get(url).context["race_rows"]
    second = owner_client.get(url).context["race_rows"]

    assert [(r["slug"], r["count"]) for r in first] == [(r["slug"], r["count"]) for r in second]


def test_small_settlements_do_not_worship_every_deity(owner_client, owner, srd_loaded):
    deity_counts = []

    for seed in range(10):
        town = Settlement.objects.create(
            owner=owner, name=f"Village {seed}", population=100, seed=seed
        )
        response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))
        context = response.context

        # Whoever follows a deity belongs to exactly one.
        assert sum(row["count"] for row in context["deity_rows"]) == context["deity_total"]
        deity_counts.append(len(context["deity_rows"]))

    # 32 deities are possible on the surface; a village of 100 hosts only a few.
    assert max(deity_counts) < 20

def test_business_preview_for_a_town(owner_client, owner, srd_loaded):
    town = Settlement.objects.create(owner=owner, name="Bigtown", population=20_000)

    response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))
    counts = {row["slug"]: row["count"] for row in response.context["business_rows"]}

    # 20,000 people and an SV of 150, even at the largest random factor (2.0), give 66.
    assert counts["shoemakers"] >= 60
    assert response.context["business_total"] == sum(counts.values())


def test_fishmongers_need_water(owner_client, owner, srd_loaded):
    dry = Settlement.objects.create(
        owner=owner, name="Dust", population=50_000, tags=["desert"])
    wet = Settlement.objects.create(
        owner=owner, name="Spring", population=50_000, tags=["desert", "water"],
        seed=dry.seed)

    def kinds(settlement):
        response = owner_client.get(reverse("world:settlement_detail", args=[settlement.pk]))
        return {row["slug"] for row in response.context["business_rows"]}

    assert "fishmongers" not in kinds(dry)
    assert "fishmongers" in kinds(wet)


def test_tiny_settlements_have_few_businesses(owner_client, owner, srd_loaded):
    for seed in range(10):
        town = Settlement.objects.create(
            owner=owner, name=f"Thorp {seed}", population=30, seed=seed)

        response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))

        # A thorp has no settlement basics, and only about 2 businesses
        # are expected at this size.
        assert response.context["business_total"] < 8


def test_settlement_basics_are_marked_on_the_page(owner_client, owner, srd_loaded):
    town = Settlement.objects.create(owner=owner, name="Millbrook", population=150, seed=3)

    response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))
    rows = {row["slug"]: row for row in response.context["business_rows"]}

    assert rows["mills"]["basic"] and rows["mills"]["count"] >= 1
    assert "(basic)" in response.content.decode()


def test_a_big_city_has_ten_established_faiths(owner_client, owner, srd_loaded):
    human = Race.objects.get(slug="human")

    for seed in range(5):
        town = Settlement.objects.create(
            owner=owner, name=f"City {seed}", population=20_000, seed=seed)
        town.dominant_races.add(human)

        context = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).context

        assert len(context["deity_rows"]) == 10
        assert sum(row["count"] for row in context["deity_rows"]) == context["deity_total"]


def test_a_village_has_four_established_faiths(owner_client, owner, srd_loaded):
    human = Race.objects.get(slug="human")

    for seed in range(5):
        town = Settlement.objects.create(
            owner=owner, name=f"Village {seed}", population=200, seed=seed)
        town.dominant_races.add(human)

        context = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).context

        assert len(context["deity_rows"]) == 4
        assert sum(row["count"] for row in context["deity_rows"]) == context["deity_total"]


def test_small_settlements_hold_only_some_of_the_races(owner_client, owner, srd_loaded):
    human = Race.objects.get(slug="human")
    race_counts = []

    for seed in range(20):
        town = Settlement.objects.create(
            owner=owner, name=f"Hamlet {seed}", population=30, seed=seed
        )
        town.dominant_races.add(human)
        response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))
        rows = response.context["race_rows"]

        assert sum(row["count"] for row in rows) == 30
        assert any(row["slug"] == "human" for row in rows)
        race_counts.append(len(rows))

    # Human always exists. Of the minorities only those near or above the 5%
    # line usually exist in a settlement of 30: never all seven races, and on
    # average only a few.
    assert min(race_counts) >= 1, race_counts
    assert max(race_counts) < 7, race_counts
    assert sum(race_counts) / len(race_counts) < 5, race_counts


def test_long_tables_are_split_into_columns():
    from world.views import _columns
    assert _columns([]) == []
    assert _columns(range(5)) == [[0, 1, 2, 3, 4]]                   # short: one table
    assert [len(c) for c in _columns(range(40))] == [14, 14, 12]     # top to bottom, then across
    assert sum(_columns(range(40)), []) == list(range(40))


def test_the_stylesheet_link_changes_with_the_file(owner_client):
    html = owner_client.get(reverse("world:settlement_list")).content.decode()
    assert "/static/css/site.css?v=" in html


def test_the_import_box_is_on_the_settlement_people_and_business_pages(owner_client, town):
    action = reverse("world:import_into_settlement", args=[town.pk])
    for url in (reverse("world:settlement_detail", args=[town.pk]),
                reverse("world:person_list", args=[town.pk]),
                reverse("world:business_list", args=[town.pk])):
        # Even before any people are generated.
        assert action in owner_client.get(url).content.decode(), url

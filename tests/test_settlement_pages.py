import pytest
from django.test import Client
from django.urls import reverse

from engine.parameters import PARAMETERS
from world.models import Settlement

pytestmark = pytest.mark.django_db


def valid_data(**overrides):
    """The form data a browser would send for a valid settlement."""
    data = {"name": "Oakford", "population": 1500, "seed": 12345, "tags": ["forest"]}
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
    ("tags", ["swampy"]),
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

def test_detail_page_works_before_any_rules_are_loaded(owner_client, owner):
    """A fresh install has no classes or deities until load_srd runs.
    The page must show its 'nothing loaded' messages instead of crashing."""
    town = Settlement.objects.create(owner=owner, name="Oakford", population=500)

    response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))

    assert response.status_code == 200
    assert response.context["class_rows"] == []
    assert response.context["deity_rows"] == []
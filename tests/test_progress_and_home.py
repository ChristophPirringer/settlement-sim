"""The progress view while people are generated, the landing page's d20 and
the favicon."""
import pytest
from django.urls import reverse

from rules.models import Race
from world.models import Person, Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def village(srd_loaded, django_user_model, client):
    user = django_user_model.objects.create_user(username="mayor", password="a-long-test-password-1")
    client.force_login(user)
    town = Settlement.objects.create(owner=user, name="Pollby", population=300, seed=5)
    town.dominant_races.set(Race.objects.filter(slug="human"))
    return town


def test_the_generate_form_has_the_progress_view(client, village):
    html = client.get(reverse("world:settlement_detail", args=[village.pk])).content.decode()
    assert 'class="generate-form"' in html
    assert reverse("world:people_generate_progress", args=[village.pk]) in html
    assert "js/generate_progress.js" in html
    # The tumbling 3D die comes from the shared d20 script, loaded first.
    assert 0 <= html.index("js/d20.js") < html.index("js/generate_progress.js")


def test_generating_in_the_background_answers_where_to_go(client, village):
    url = reverse("world:people_generate", args=[village.pk])
    answer = client.post(url, HTTP_X_GENERATE_PROGRESS="1").json()
    assert answer == {"redirect": reverse("world:person_list", args=[village.pk])}
    assert Person.objects.filter(settlement=village).count() == 300
    state = client.get(reverse("world:people_generate_progress", args=[village.pk])).json()
    assert state["share"] == 1
    # The success message waits for the page the browser goes to.
    page = client.get(answer["redirect"]).content.decode()
    assert "300 people generated." in page


def test_hand_edits_are_confirmed_the_plain_way(client, village):
    url = reverse("world:people_generate", args=[village.pk])
    client.post(url)
    Person.objects.filter(settlement=village).update(edited=True)
    assert client.post(url, HTTP_X_GENERATE_PROGRESS="1").json() == {"confirm": True}
    assert "Generate again and lose the edits" in client.post(url).content.decode()


def test_progress_is_only_for_the_owner(village, django_user_model):
    from django.test import Client

    other = Client()
    other.force_login(django_user_model.objects.create_user(username="stranger", password="x-long-pass-12"))
    response = other.get(reverse("world:people_generate_progress", args=[village.pk]))
    assert response.status_code == 404


def test_the_landing_page_has_a_big_d20_and_every_page_a_favicon(client):
    html = client.get(reverse("core:home")).content.decode()
    assert 'class="big-d20"' in html and "js/big_d20.js" in html
    assert html.index("js/d20.js") < html.index("js/big_d20.js")
    assert 'rel="icon"' in html and "img/favicon.svg" in html

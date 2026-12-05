import pytest
from django.contrib.auth.models import Group
from django.db import IntegrityError
from django.urls import reverse

from accounts.roles import MODERATOR
from rules.models import Race, Source

pytestmark = pytest.mark.django_db


@pytest.fixture
def srd(db):
    return Source.objects.create(name="System Reference Document 3.5",
                                 abbreviation="SRD", is_srd=True)


def test_race_has_sensible_defaults(srd):
    human = Race.objects.create(name="Human", slug="human", source=srd)

    assert human.size == "medium"
    assert human.base_speed == 30
    assert human.level_adjustment == 0
    assert str(human) == "Human"  # __str__ is what the admin shows


def test_race_slugs_must_be_unique(srd):
    Race.objects.create(name="Human", slug="human", source=srd)

    # The database itself refuses the duplicate.
    with pytest.raises(IntegrityError):
        Race.objects.create(name="Humans", slug="human", source=srd)


def test_moderator_can_open_race_admin(client, django_user_model):
    user = django_user_model.objects.create_user(
        username="mod", password="a-long-test-password-1", is_staff=True
    )
    user.groups.add(Group.objects.get(name=MODERATOR))
    client.force_login(user)

    response = client.get(reverse("admin:rules_race_changelist"))

    assert response.status_code == 200
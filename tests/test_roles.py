import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from accounts.roles import MODERATOR

pytestmark = pytest.mark.django_db


@pytest.fixture
def moderator(django_user_model):
    """A staff account that belongs to the Moderator group."""
    user = django_user_model.objects.create_user(
        username="mod", password="a-long-test-password-1", is_staff=True
    )
    user.groups.add(Group.objects.get(name=MODERATOR))
    return user


def test_moderator_group_has_invite_permissions_but_cannot_delete():
    group = Group.objects.get(name=MODERATOR)
    codenames = set(group.permissions.values_list("codename", flat=True))

    assert {"add_invite", "change_invite", "view_invite"} <= codenames
    assert "delete_invite" not in codenames


def test_moderator_can_open_invite_admin(client, moderator):
    client.force_login(moderator)  # skip the login form, just be logged in
    response = client.get(reverse("admin:accounts_invite_changelist"))
    assert response.status_code == 200


def test_moderator_cannot_manage_users(client, moderator):
    client.force_login(moderator)
    response = client.get(reverse("admin:auth_user_changelist"))
    # 403 = "Forbidden": logged in, but not allowed.
    assert response.status_code == 403


def test_normal_user_cannot_enter_admin(client, django_user_model):
    user = django_user_model.objects.create_user(
        username="plain", password="a-long-test-password-1"
    )
    client.force_login(user)
    response = client.get(reverse("admin:index"))
    # Not staff, so the admin redirects to its own login page.
    assert response.status_code == 302
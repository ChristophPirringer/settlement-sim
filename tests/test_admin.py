import pytest
from django.urls import reverse

# The admin reads and writes the database, so tests that use it must say so.
# pytest creates a throwaway test database and removes it afterwards;
# your real db.sqlite3 is never touched.
pytestmark = pytest.mark.django_db


def test_admin_redirects_anonymous_visitors_to_login(client):
    """A visitor who is not logged in must not see the admin."""
    response = client.get(reverse("admin:index"))

    # 302 means "redirect". The visitor is sent to the login page.
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


def test_superuser_can_open_admin(admin_client):
    """admin_client is a pytest-django fixture: a fake browser that is
    already logged in as a temporary superuser."""
    response = admin_client.get(reverse("admin:index"))

    assert response.status_code == 200
import pytest
from django.urls import reverse

# These pages touch the database (sessions, users), so allow it.
pytestmark = pytest.mark.django_db


def test_login_page_loads(client):
    """allauth's login page is reachable through its route name."""
    response = client.get(reverse("account_login"))
    assert response.status_code == 200


def test_signup_page_loads(client):
    response = client.get(reverse("account_signup"))
    assert response.status_code == 200


def test_unverified_user_cannot_log_in(client, django_user_model):
    """With ACCOUNT_EMAIL_VERIFICATION = "mandatory", a freshly created
    user (no verified email) must not get a logged-in session."""
    django_user_model.objects.create_user(
        username="newcomer", email="new@example.com", password="a-long-test-password-1"
    )

    response = client.post(
        reverse("account_login"),
        {"login": "newcomer", "password": "a-long-test-password-1"},
    )

    # No session was created: the user is still anonymous.
    assert "_auth_user_id" not in client.session

def test_allauth_pages_use_our_layout(client):
    """The login page must be wrapped in our base.html (header and footer),
    proving that the allauth template override is active."""
    response = client.get(reverse("account_login"))
    html = response.content.decode()

    # "site-header" is a CSS class that only our base.html contains.
    assert 'class="site-header"' in html
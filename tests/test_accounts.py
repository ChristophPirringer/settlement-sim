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
    # The arrows to the top and bottom of long pages come with it.
    assert 'class="page-arrows no-print"' in html and "page_arrows.js" in html

from accounts.models import Invite


def _signup_data(code):
    """Helper: the form data a visitor would submit."""
    return {
        "email": "invited@example.com",
        "username": "invited",
        "password1": "a-long-test-password-1",
        "password2": "a-long-test-password-1",
        "invite_code": code,
    }


def test_signup_without_valid_code_is_rejected(client, django_user_model):
    client.post(reverse("account_signup"), _signup_data("not-a-real-code"))

    # No account must have been created.
    assert not django_user_model.objects.filter(username="invited").exists()


def test_signup_with_valid_code_creates_user_and_uses_code(client, django_user_model):
    invite = Invite.objects.create(note="test")

    client.post(reverse("account_signup"), _signup_data(invite.code))

    user = django_user_model.objects.get(username="invited")
    invite.refresh_from_db()  # reload the row to see changes made by the view
    assert invite.used_by == user


def test_invite_code_cannot_be_reused(client, django_user_model):
    invite = Invite.objects.create()
    client.post(reverse("account_signup"), _signup_data(invite.code))

    # A second person tries the same code.
    second = _signup_data(invite.code)
    second.update(email="other@example.com", username="other")
    client.post(reverse("account_signup"), second)

    assert not django_user_model.objects.filter(username="other").exists()
import pytest
from django.core.management import call_command


@pytest.fixture
def srd_loaded(db):
    """Fill the throwaway test database with the rules data."""
    call_command("load_srd")


@pytest.fixture
def member_client(client, django_user_model):
    """A fake browser logged in as an ordinary (non-staff) user."""
    user = django_user_model.objects.create_user(
        username="member", password="a-long-test-password-1"
    )
    client.force_login(user)
    return client
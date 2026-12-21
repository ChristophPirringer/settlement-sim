"""Shared test setup.

Speed: the SRD rules data is loaded ONCE per test session into the test
database (django_db_setup below), not before every test. Every test runs in a
transaction that is rolled back afterwards, so a test may change or delete
rules data freely: the next test sees the loaded data again.

Tests that need an empty rules database (they build their own small data)
use the empty_rules fixture.
"""
import io

import pytest
from django.core.management import call_command


@pytest.fixture(scope="session", autouse=True)
def _fast_passwords():
    """Real password hashing is slow on purpose; tests only need it to work."""
    from django.test.utils import override_settings

    # Generated towns get everyone's details at once, so tests can look at
    # anyone; tests/test_lazy_details.py checks the lazy way.
    with override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
                           GENERATE_ALL_DETAILS=True):
        yield


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """The test database, with the rules data loaded once."""
    with django_db_blocker.unblock():
        call_command("load_srd", stdout=io.StringIO())


@pytest.fixture
def srd_loaded(db):
    """The rules data (already loaded for the whole session)."""


@pytest.fixture
def empty_rules(db):
    """An empty rules database, for tests that build their own data. Only
    inside this test's transaction: the loaded data is back afterwards."""
    from rules import models
    from world.models import District, Office

    Office.objects.all().delete()
    District.objects.all().delete()
    # Entries that point to others first; sources last (they are PROTECTed).
    for model in (models.Role, models.BusinessType, models.Deity, models.Domain, models.Profession,
                  models.Race, models.RacialTrait, models.CharacterClass, models.Spell,
                  models.Feat, models.Item, models.PersonalItem, models.Resource, models.DistrictType, models.Guild, models.Familiar,
                  models.PersonalityType, models.Disease,
                  models.Source):
        model.objects.all().delete()


@pytest.fixture
def member_client(client, django_user_model):
    """A fake browser logged in as an ordinary (non-staff) user."""
    user = django_user_model.objects.create_user(
        username="member", password="a-long-test-password-1"
    )
    client.force_login(user)
    return client


@pytest.fixture(scope="module")
def module_owner(django_db_setup, django_db_blocker):
    """A user who owns the shared towns of one test file (make_town). Deleted
    with their towns when the file's tests are done."""
    from django.contrib.auth import get_user_model

    with django_db_blocker.unblock():
        user = get_user_model().objects.create_user(
            username="town-owner", password="a-long-test-password-1")
    yield user
    with django_db_blocker.unblock():
        user.delete()  # their settlements, people and businesses go with them
    _SHARED_TOWNS.clear()


@pytest.fixture(scope="module")
def make_town(module_owner, django_db_blocker):
    """Build a generated settlement once for a whole test file.

    Generating people is the slow part of the tests, so a file builds its
    towns once and its tests share them. Tests run in transactions that are
    rolled back, so a test may change a shared town (edit, generate again):
    the next test sees it as built.
    """
    from rules.models import Race
    from world.generation import generate_people
    from world.models import Settlement

    def make(name, population, seed, races=("human",), parameters=None, generate=True, tags=()):
        with django_db_blocker.unblock():
            town = Settlement.objects.create(
                owner=module_owner, name=name, population=population, seed=seed,
                parameters=parameters or {}, tags=list(tags))
            town.dominant_races.set(Race.objects.filter(slug__in=races))
            if generate:
                generate_people(town)
        _SHARED_TOWNS.append(town)
        return town
    return make


# The shared towns of the current test file (make_town).
_SHARED_TOWNS = []


@pytest.fixture(autouse=True)
def _fresh_shared_towns(django_db_blocker):
    """A test that changed a shared town was rolled back in the database, but
    the town object still holds its values: read them again before each test."""
    if _SHARED_TOWNS:
        from world.models import Settlement

        with django_db_blocker.unblock():
            # A town built inside a test was rolled back with that test.
            existing = set(Settlement.objects.filter(
                pk__in=[town.pk for town in _SHARED_TOWNS]).values_list("pk", flat=True))
            _SHARED_TOWNS[:] = [town for town in _SHARED_TOWNS if town.pk in existing]
            for town in _SHARED_TOWNS:
                town.refresh_from_db()


@pytest.fixture(autouse=True)
def _jobs_inline(monkeypatch):
    """Background generation (world/jobs.py) runs in the test's own thread:
    a thread of its own would not see the test's open transaction."""
    from world import jobs

    monkeypatch.setattr(jobs, "RUN_INLINE", True)


@pytest.fixture(autouse=True)
def _days_inline(monkeypatch):
    """The town's day (world/schedules.py) is made in the test's own thread,
    and no day is kept from one test to the next: the database was rolled
    back, the memory was not."""
    from world import schedules

    monkeypatch.setattr(schedules, "RUN_INLINE", True)
    schedules._days.clear()
    schedules._failed.clear()
    yield
    schedules._days.clear()

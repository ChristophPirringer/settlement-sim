import pytest
from django.core.exceptions import ValidationError

from engine.parameters import MAX_POPULATION, MIN_POPULATION, PARAMETERS
from world.models import Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1"
    )


def test_a_new_settlement_gets_a_seed_and_neutral_sliders(owner):
    town = Settlement.objects.create(owner=owner, name="Oakford", population=1500)

    assert 0 <= town.seed < 2**31
    # No sliders were set, so all of them count as 50.
    assert town.effective_parameters == {name: 50 for name in PARAMETERS}
    assert town.tag_set == {"temperate"}  # the default climate
    assert town.size_class == "Small town"
    assert str(town) == "Oakford"


@pytest.mark.parametrize("population", [MIN_POPULATION - 1, MAX_POPULATION + 1])
def test_population_limits_are_enforced(owner, population):
    town = Settlement(owner=owner, name="Oakford", population=population)

    with pytest.raises(ValidationError):
        town.full_clean()


def test_unknown_tags_are_rejected(owner):
    town = Settlement(owner=owner, name="Oakford", population=500, tags=["swampy"])

    with pytest.raises(ValidationError):
        town.full_clean()


def test_bad_slider_names_and_values_are_rejected(owner):
    unknown_name = Settlement(
        owner=owner, name="A", population=500, parameters={"coolness": 5}
    )
    out_of_range = Settlement(
        owner=owner, name="B", population=500, parameters={"wealth": 101}
    )

    with pytest.raises(ValidationError):
        unknown_name.full_clean()
    with pytest.raises(ValidationError):
        out_of_range.full_clean()


def test_deleting_the_owner_deletes_their_settlements(owner):
    Settlement.objects.create(owner=owner, name="Oakford", population=500)

    owner.delete()

    assert Settlement.objects.count() == 0
import pytest

from engine.marriage import EXPECTED_GAP, STATUSES, WINDOW, life_position
from rules.models import Race
from world.generation import generate_people
from world.models import MaritalStatus, Person, Settlement

pytestmark = pytest.mark.django_db

# A widowed person's partner is their late spouse, a deceased light record.
PAIRED = ("married", "courting")


@pytest.fixture(scope="module")
def town(make_town):
    """Built once for this file (conftest.make_town)."""
    return make_town("Greenhaven", 3000, 5)


@pytest.fixture(scope="module")
def mixed_towns(make_town):
    """Human and elf towns that reject and welcome mixed couples."""
    return {
        acceptance: make_town(f"Town {acceptance}", 1500, 9, races=("human", "elf"),
                              parameters={"homogeneity": 0, "intermarriage": acceptance})
        for acceptance in (0, 100)
    }


def couples_of(town):
    """A list of (man, woman) pairs: the mixed-sex couples, married or courting."""
    men = town.people.filter(
        sex="male", partner__sex="female", marital_status__in=PAIRED).select_related(
        "race", "partner__race")
    return [(man, man.partner) for man in men]


def all_couples(town):
    """Every couple once, as (person, partner)."""
    people = town.people.filter(marital_status__in=PAIRED).select_related("partner")
    return [(p, p.partner) for p in people if p.index < p.partner.index]


def position(person):
    return life_position(person.age, person.race.adulthood_age, person.race.venerable_age)


def test_partner_links_are_consistent(town):
    by_id = {person.id: person for person in Person.records.filter(settlement=town)}
    assert any(person.partner_id for person in by_id.values())
    for person in town.people.all():
        if person.marital_status in PAIRED:
            partner = by_id[person.partner_id]
            assert partner.partner_id == person.id
            assert partner.marital_status == person.marital_status
            assert partner.presence == "resident"
        elif person.marital_status == "widowed":
            assert by_id[person.partner_id].presence == "deceased"
        else:
            assert person.partner_id is None


def test_a_town_has_courting_and_same_sex_couples(town):
    couples = all_couples(town)
    courting = [c for c in couples if c[0].marital_status == "courting"]
    same_sex = [c for c in couples if c[0].sex == c[1].sex]
    assert len(courting) > 30
    assert len(same_sex) > 5
    assert len(same_sex) < 0.1 * len(couples)


def test_only_married_mixed_sex_couples_can_have_children(town):
    for person in town.people.select_related("partner"):
        expected = (
            person.marital_status == "married"
            and person.partner is not None
            and person.partner.sex != person.sex
        )
        assert person.can_have_children == expected


def test_couples_are_close_in_age_even_across_races(mixed_towns):
    couples = couples_of(mixed_towns[100])
    gaps = [position(husband) - position(wife) for husband, wife in couples]
    assert len(couples) > 100
    assert all(abs(gap - EXPECTED_GAP) <= WINDOW + 1e-6 for gap in gaps)
    assert sum(1 for gap in gaps if abs(gap) <= 5) / len(gaps) > 0.5


def test_older_people_are_more_often_widowed(town):
    def widowed_share(groups):
        people = town.people.filter(age_group__in=groups)
        return people.filter(marital_status="widowed").count() / people.count()

    assert widowed_share(["old", "venerable"]) > widowed_share(["adult"]) + 0.2


def test_the_intermarriage_slider_controls_mixed_couples(mixed_towns):
    def mixed(acceptance):
        couples = couples_of(mixed_towns[acceptance])
        return sum(1 for husband, wife in couples if husband.race_id != wife.race_id)

    assert mixed(0) == 0
    assert mixed(100) > 10


def test_the_model_choices_match_the_engine():
    assert set(MaritalStatus.values) == set(STATUSES)
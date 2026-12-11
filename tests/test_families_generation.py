from collections import Counter

import pytest
from django.test import Client
from django.db.models import F
from django.urls import reverse

from engine.faiths import DEVOUT_CLASSES
from rules.models import Race
from world.generation import generate_people
from world.models import Person, Presence, Settlement
from world.previews import faith_counts, holy_site_rows

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="genealogist", password="a-long-test-password-1")


@pytest.fixture
def town(owner, srd_loaded):
    settlement = Settlement.objects.create(
        owner=owner, name="Ashby", population=1200, seed=11,
        parameters={"religiosity": 80, "intermarriage": 80})
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    generate_people(settlement)
    return settlement


def test_the_population_counts_inhabitants_only(town):
    assert town.people.count() == 1200
    records = Person.records.filter(settlement=town)
    assert records.count() > 1200
    assert set(records.values_list("presence", flat=True)) == set(Presence.values)
    assert not records.exclude(presence=Presence.RESIDENT).filter(
        character_class__isnull=False).exists()


def test_every_inhabitant_has_parents_and_parents_are_older(town):
    for person in town.people.select_related("mother", "father", "race"):
        assert person.mother and person.father
        assert person.mother.sex == "female" and person.father.sex == "male"
        for parent in (person.mother, person.father):
            assert parent.birth_years_ago - person.birth_years_ago >= 10


def test_some_inhabitants_are_parent_and_child(town):
    linked = town.people.filter(mother__presence=Presence.RESIDENT).count()
    assert linked > 50


def test_isolation_changes_how_many_have_parents_here(owner, srd_loaded):
    def linked(isolation):
        settlement = Settlement.objects.create(
            owner=owner, name=f"Iso {isolation}", population=600, seed=5,
            parameters={"isolation": isolation})
        settlement.dominant_races.add(Race.objects.get(slug="human"))
        generate_people(settlement)
        return settlement.people.filter(mother__presence=Presence.RESIDENT).count()

    assert linked(0) < linked(100)


def test_widowed_inhabitants_have_a_dead_partner(town):
    widowed = town.people.filter(marital_status="widowed").select_related("partner")
    assert widowed.exists()
    for person in widowed:
        assert person.partner.presence == Presence.DECEASED


def test_married_couples_share_a_family_name(town):
    married = town.people.filter(marital_status="married", partner__presence=Presence.RESIDENT)
    for person in married.select_related("partner")[:200]:
        if person.sex != person.partner.sex:
            assert person.family_name == person.partner.family_name
    assert married.exclude(birth_family_name=F("family_name")).exists()




def test_faiths_match_the_settlement_page(town):
    counts = faith_counts(town)["counts"]
    stored = Counter(town.people.exclude(deity=None).values_list("deity__slug", flat=True))
    assert stored == Counter({slug: n for slug, n in counts.items() if n})
    assert not town.people.filter(character_class__slug__in=DEVOUT_CLASSES, deity=None).exists()


def test_holy_sites_are_staffed_by_followers_of_their_deity(town):
    rows = holy_site_rows(town)
    assert rows
    sites = town.businesses.filter(business_type__holy_site=True)
    assert sites.count() == sum(row["count"] for row in rows)
    assert not sites.filter(deity=None).exists()
    staffed = 0
    for site in sites.prefetch_related("staff"):
        for person in site.staff.all():
            assert person.deity_id == site.deity_id
            staffed += 1
    assert staffed > 0


def test_inhabitants_have_skills_from_their_profession(town):
    with_job = town.people.exclude(profession=None).select_related("profession")[:300]
    for person in with_job:
        assert person.skills
        main = person.profession.skills[0]
        assert person.skills.get(main, 0) >= 1, (person.profession.name, person.skills)
    assert not Person.records.filter(settlement=town).exclude(
        presence=Presence.RESIDENT).exclude(skills={}).exists()


def test_the_person_page_shows_the_family_tree(owner, town):
    client = Client()
    client.force_login(owner)
    person = town.people.filter(mother__presence=Presence.RESIDENT).first()
    page = client.get(reverse("world:person_detail", args=[town.pk, person.number]))
    assert page.status_code == 200
    text = page.content.decode()
    assert person.mother.full_name in text
    assert "Skills" in text

    dead = Person.records.filter(settlement=town, presence=Presence.DECEASED).first()
    page = client.get(reverse("world:person_detail", args=[town.pk, dead.number]))
    assert "died aged" in page.content.decode()

    other = Client()
    other.force_login(type(owner).objects.create_user(username="stranger", password="x-long-pass-123"))
    assert other.get(reverse("world:person_detail", args=[town.pk, person.number])).status_code == 404


def test_regenerating_replaces_all_records(town):
    first = Person.records.filter(settlement=town).count()
    generate_people(town)
    assert Person.records.filter(settlement=town).count() == first

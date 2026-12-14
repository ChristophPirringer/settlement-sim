"""Households and where they live (districts step 3): engine/households.py
and the residents of generated districts."""
import csv
import io
import random

import pytest
from django.urls import reverse

from engine.districts import quarter_share
from engine.households import form_households, place_households
from world.models import Person, Presence

pytestmark = pytest.mark.django_db


# --- the engine ---------------------------------------------------------------------

def test_couples_children_and_widows_share_a_household():
    # 0 and 1 are married with a child here (10); 2 is widowed, the mother of 0;
    # 3 lives alone; 4 and 5 are only courting (no spouse entry).
    rng = random.Random(1)
    households = form_households(
        residents=[0, 1, 2, 3, 4, 5], spouse={0: 1, 1: 0}, parents={0: [2]},
        children_here={0: [10], 1: [10]}, widowed=[2], rng=rng)
    members = sorted(m for h in households for m in h)
    assert members == [0, 1, 2, 3, 4, 5, 10]  # everyone once, the child too
    home = {m: i for i, h in enumerate(households) for m in h}
    assert home[0] == home[1] == home[10]
    assert home[3] != home[0] and home[4] != home[5]


def _districts():
    return [
        {"number": 1, "wealth": 80, "adults": 400, "neighbours": [2, 3], "race": None},
        {"number": 2, "wealth": 50, "adults": 400, "neighbours": [1, 3], "race": None},
        {"number": 3, "wealth": 30, "adults": 200, "neighbours": [1, 2], "race": "halfling"},
    ]


def _info(rng, halflings=200, others=800):
    races = ["halfling"] * halflings + ["human"] * others
    rng.shuffle(races)
    return [{"wealth": rng.lognormvariate(4, 1), "race": race, "adults": 1,
             "owner_of": None, "works_in": None} for race in races]


def test_placement_is_complete_and_reproducible():
    info = _info(random.Random(2))
    households = [[i] for i in range(len(info))]
    first = place_households(7, households, _districts(), info, 50)
    assert first == place_households(7, households, _districts(), info, 50)
    assert set(first) <= {1, 2, 3} and None not in first


def test_racial_quarters_follow_segregation():
    info = _info(random.Random(3))
    households = [[i] for i in range(len(info))]

    def share_in_quarter(segregation):
        places = place_households(4, households, _districts(), info, segregation)
        here = [h["race"] for h, n in zip(info, places) if n == 3]
        return here.count("halfling") / len(here)

    low, high = share_in_quarter(10), share_in_quarter(95)
    assert high > 0.7 > low
    assert quarter_share(95) > quarter_share(60) == 0.5


def test_owners_live_at_their_business_and_wealth_sorts():
    rng = random.Random(5)
    info = _info(rng, halflings=0, others=1000)
    info[0]["owner_of"] = 3
    households = [[i] for i in range(len(info))]
    places = place_households(6, households, _districts(), info, 0)
    assert places[0] == 3

    def median(number):
        values = sorted(h["wealth"] for h, n in zip(info, places) if n == number)
        return values[len(values) // 2]

    assert median(1) > median(3)


def test_no_districts_no_places():
    assert place_households(1, [[0]], [], [{"wealth": 1, "race": "human", "adults": 1}], 50) == [None]


# --- a generated town -----------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Burrowford", 3000, 9, races=("human", "halfling"),
                     parameters={"segregation": 95, "homogeneity": 30})


def test_everyone_has_a_home(town):
    records = Person.records.filter(settlement=town)
    living = records.filter(presence__in=[Presence.RESIDENT, Presence.CHILD])
    assert not living.filter(household=None).exists()
    assert not living.filter(district=None).exists()
    assert not records.filter(presence__in=[Presence.AWAY, Presence.DECEASED]).exclude(district=None).exists()
    # A household lives in one district; spouses share one.
    places = {}
    for household, district in living.values_list("household", "district"):
        assert places.setdefault(household, district) == district
    for person in town.people.filter(marital_status="married").exclude(partner=None).select_related("partner")[:200]:
        if person.partner.presence == Presence.RESIDENT:
            assert person.partner.household == person.household


def test_district_adults_are_the_residents(town):
    for district in town.districts.all():
        assert district.adults == town.people.filter(district=district).count()


def test_owners_live_at_their_business(town):
    # At a business of the household (an owner of two, or a couple of
    # owners, lives at one of them); a household of a race with a quarter
    # may live in the quarter instead.
    owned = list(town.businesses.exclude(owner=None).select_related("owner"))
    assert owned
    quartered = set(town.districts.exclude(race=None).values_list("race__slug", flat=True))
    races, shops = {}, {}
    for household, race in Person.records.filter(settlement=town).values_list("household", "race__slug"):
        races.setdefault(household, set()).add(race)
    for business in owned:
        shops.setdefault(business.owner.household, set()).add(business.district_id)
    checked = 0
    for business in owned:
        if not races[business.owner.household] & quartered:
            assert business.owner.district_id in shops[business.owner.household]
            checked += 1
    assert checked


def test_the_pages_show_the_residents(town, client):
    client.force_login(town.owner)
    district = town.districts.first()
    page = client.get(reverse("world:district_detail", args=[town.pk, district.number])).content.decode()
    assert "Residents" in page and f"?district={district.number}" in page
    listing = client.get(reverse("world:person_list", args=[town.pk]) + f"?district={district.number}")
    assert f"Showing {district.adults} people" in listing.content.decode()
    assert client.get(reverse("world:person_list", args=[town.pk]) + "?district=x").status_code == 200
    sorted_page = client.get(reverse("world:person_list", args=[town.pk]) + "?sort=district")
    assert sorted_page.status_code == 200
    married = town.people.filter(marital_status="married").exclude(partner=None).first()
    person = client.get(reverse("world:person_detail", args=[town.pk, married.number])).content.decode()
    assert "Lives in" in person and married.district.name in person


def test_the_export_says_where_people_live(town, client):
    client.force_login(town.owner)
    data = client.get(reverse("world:people_export", args=[town.pk])).content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(data)))
    assert rows[0]["district"] and rows[0]["household"]


# --- step 4: hand edits -----------------------------------------------------------------

def test_renaming_a_district_and_its_streets(town, client):
    from world.districts import store_districts

    client.force_login(town.owner)
    district = town.districts.filter(streets__isnull=False).distinct().first() or town.districts.first()
    url = reverse("world:district_edit", args=[town.pk, district.number])
    assert client.get(url).status_code == 200
    streets = list(district.streets.all())
    data = {"name": "Old Town", **{f"street-{s.pk}": f"Renamed Lane {i}" for i, s in enumerate(streets)}}
    response = client.post(url, data)
    assert response.status_code == 302
    district.refresh_from_db()
    assert district.name == "Old Town" and district.edited
    assert all(s.edited for s in district.streets.all()) and len(streets) == district.streets.count()
    # Taken names are refused.
    other = town.districts.exclude(pk=district.pk).first()
    refused = client.post(reverse("world:district_edit", args=[town.pk, other.number]), {"name": "Old Town"})
    assert refused.status_code == 200 and "already has this name" in refused.content.decode()
    # Made again (the same plan): the names stay.
    rows, street_rows = store_districts(town)
    assert rows[district.number].name == "Old Town" and rows[district.number].edited
    kept = {s.name for (number, _slug), s in street_rows.items() if number == district.number}
    assert kept == {f"Renamed Lane {i}" for i in range(len(streets))}


def test_moving_a_business(town, client):
    client.force_login(town.owner)
    business = town.businesses.select_related("district").first()
    old = business.district
    target = town.districts.exclude(pk=old.pk).first()
    url = reverse("world:business_edit", args=[town.pk, business.pk])
    page = client.get(url).content.decode()
    assert 'name="district"' in page and 'name="street"' in page
    data = {"business_type": business.business_type_id, "owner": business.owner_id or "",
            "deity": business.deity_id or "", "staff": list(business.staff.values_list("pk", flat=True)),
            "district": target.pk, "street": ""}
    wrong = town.districts.get(pk=old.pk).streets.first()
    if wrong:
        bad = client.post(url, {**data, "street": wrong.pk})
        assert bad.status_code == 200 and bad.context["form"].errors["street"]
    response = client.post(url, data)
    assert response.status_code == 302, response.context and response.context["form"].errors
    business.refresh_from_db()
    assert business.district == target and business.street is None and business.edited
    slug = business.business_type.slug
    for district in (old, target):
        district.refresh_from_db()
        assert district.businesses.get(slug, 0) == town.businesses.filter(
            district=district, business_type__slug=slug).count()
    # A form without the place leaves it as it is.
    client.post(url, {key: value for key, value in data.items() if key not in ("district", "street")})
    business.refresh_from_db()
    assert business.district == target


def test_moving_a_household(town, client):
    client.force_login(town.owner)
    person = town.people.filter(marital_status="married").exclude(district=None).first()
    members = list(Person.records.filter(settlement=town, household=person.household))
    target = town.districts.exclude(pk=person.district_id).first()
    old = person.district
    page = client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert "Move the household" in page
    response = client.post(reverse("world:household_move", args=[town.pk, person.number]),
                           {"district": target.pk})
    assert response.status_code == 302
    moved = Person.records.filter(pk__in=[m.pk for m in members])
    assert set(moved.values_list("district", flat=True)) == {target.pk}
    assert all(moved.values_list("edited", flat=True))
    for district in (old, target):
        district.refresh_from_db()
        assert district.adults == town.people.filter(district=district).count()
    assert client.get(reverse("world:household_move", args=[town.pk, person.number])).status_code == 405


def test_names_survive_a_new_plan_without_people(srd_loaded, django_user_model, client):
    from world.districts import ensure_districts
    from world.models import Settlement

    owner = django_user_model.objects.create_user(username="namer", password="a-long-test-password-1")
    town = Settlement.objects.create(owner=owner, name="Planned", population=9000, seed=3)
    ensure_districts(town)
    client.force_login(owner)
    client.post(reverse("world:district_edit", args=[town.pk, 1]), {"name": "Moot Hill"})
    town.population = 20_000
    town.save()
    ensure_districts(town)
    first = town.districts.get(number=1)
    assert first.name == "Moot Hill"  # still the market, number 1


def test_the_summary_shows_shares(town, client):
    import re

    client.force_login(town.owner)
    page = client.get(reverse("world:person_list", args=[town.pk])).content.decode()
    shares = [float(v) for v in re.findall(r'<span class="muted share">\((\d+(?:\.\d)?)%\)</span>', page)]
    assert shares and all(0 <= v <= 100 for v in shares)
    # The sexes add up to the whole.
    sexes = re.search(r"Sex</th>.*?</tbody>", page, re.S).group(0)
    values = [float(v) for v in re.findall(r"\((\d+(?:\.\d)?)%\)", sexes)]
    assert abs(sum(values) - 100) < 0.3

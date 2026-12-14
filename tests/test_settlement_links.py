"""Links from the settlement page to rules pages and to the people and
businesses behind each number; the business pages."""
import re

import pytest
from django.urls import reverse

from rules.models import BusinessType

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Linkham", 600, 8, parameters={"religiosity": 70})


@pytest.fixture
def owner(town, client):
    client.force_login(town.owner)
    return client


def _get(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    return response.content.decode()


def test_every_business_type_has_a_description(srd_loaded):
    for business_type in BusinessType.objects.all():
        sentences = business_type.description.count(". ") + 1
        assert business_type.description and 1 <= sentences <= 3, business_type.slug


def test_settlement_page_links_names_and_numbers(town, owner):
    html = _get(owner, reverse("world:settlement_detail", args=[town.pk]))
    people = reverse("world:person_list", args=[town.pk])
    businesses = reverse("world:business_list", args=[town.pk])
    assert reverse("rules:race_detail", args=["human"]) in html
    assert f'{people}?race=human#inhabitants' in html
    assert f'{people}?class=commoner#inhabitants' in html
    assert reverse("rules:class_detail", args=["commoner"]) in html
    assert f"{people}?deity=" in html and "/rules/deities/" in html
    assert f"{businesses}?type=" in html and "/rules/businesses/" in html
    # Every linked page opens.
    for url in set(re.findall(r'href="(/(?:rules|settlements)/[^"#]*)', html)):
        if "/delete/" not in url and "/edit/" not in url:
            assert owner.get(url.replace("&amp;", "&")).status_code == 200, url


def test_a_race_number_lists_exactly_those_people(town, owner):
    dwarves_or_humans = town.people.filter(race__slug="human").count()
    html = _get(owner, reverse("world:person_list", args=[town.pk]) + "?race=human")
    assert f"Showing {dwarves_or_humans} people" in html
    commoners = town.people.filter(character_class__slug="commoner", race__slug="human").count()
    html = _get(owner, reverse("world:person_list", args=[town.pk]) + "?race=human&class=commoner")
    assert f"Showing {commoners} people" in html
    # Sorting and the next page keep the filter.
    assert "sort=name&amp;race=human&amp;class=commoner" in html


def test_people_filters_cover_the_summary_tables(town, owner):
    url = reverse("world:person_list", args=[town.pk])
    html = _get(owner, url)
    for parameter in ("race", "class", "level", "age", "sex", "marital"):
        assert f'href="?{parameter}=' in html, parameter
    # Deities are summed up on the settlement page, which links to ?deity=.
    assert 'href="?deity=' not in html
    unaffiliated = town.people.filter(deity=None).count()
    assert f"Showing {unaffiliated} people" in _get(owner, url + "?deity=none")
    assert "Nobody here fits." in _get(owner, url + "?level=99")
    assert "Nobody here fits." in _get(owner, url + "?level=x")


def test_a_business_number_lists_those_businesses(town, owner):
    business = town.businesses.exclude(owner=None).select_related("business_type").first()
    kind = business.business_type
    count = town.businesses.filter(business_type=kind).count()
    html = _get(owner, reverse("world:business_list", args=[town.pk]) + f"?type={kind.slug}")
    noun = "business" if count == 1 else "businesses"
    assert f"Showing {count} {noun}" in html
    assert reverse("world:business_detail", args=[town.pk, business.pk]) in html
    for other in town.businesses.filter(business_type=kind):
        assert str(other).replace("&", "&amp;").replace("'", "&#x27;") in html


def test_business_page_shows_kind_owner_and_staff(town, owner):
    business = town.businesses.exclude(owner=None).select_related("business_type", "owner").first()
    html = _get(owner, reverse("world:business_detail", args=[town.pk, business.pk]))
    assert business.business_type.description[:40] in html
    assert reverse("rules:business_detail", args=[business.business_type.slug]) in html
    assert reverse("world:person_detail", args=[town.pk, business.owner.number]) in html
    for person in business.staff.all():
        assert reverse("world:person_detail", args=[town.pk, person.number]) in html


def test_holy_site_numbers_filter_by_deity(town, owner):
    site = town.businesses.exclude(deity=None).select_related("business_type", "deity").first()
    count = town.businesses.filter(business_type=site.business_type, deity=site.deity).count()
    url = (reverse("world:business_list", args=[town.pk])
           + f"?type={site.business_type.slug}&deity={site.deity.slug}")
    html = _get(owner, url)
    noun = "business" if count == 1 else "businesses"
    assert f"Showing {count} {noun}" in html


def test_others_cannot_see_a_business(town, member_client):
    business = town.businesses.first()
    url = reverse("world:business_detail", args=[town.pk, business.pk])
    assert member_client.get(url).status_code == 404


def test_rules_business_pages(member_client, srd_loaded):
    html = _get(member_client, reverse("rules:business_list"))
    assert "Holy sites" in html and "Blacksmiths" in html
    html = _get(member_client, reverse("rules:business_detail", args=["blacksmiths"]))
    assert "forge" in html and "Blacksmith" in html


def test_numbers_lead_to_businesses_holy_sites_and_the_top_character(town, owner):
    from world.models import Person
    html = _get(owner, reverse("world:settlement_detail", args=[town.pk]))
    businesses = reverse("world:business_list", args=[town.pk])
    trade = town.businesses.filter(business_type__holy_site=False).select_related("business_type").first()
    assert f'{businesses}?type={trade.business_type.slug}"' in html
    site = town.businesses.filter(business_type__holy_site=True).select_related("business_type", "deity").first()
    assert f"{businesses}?type={site.business_type.slug}&amp;deity={site.deity.slug}" in html
    # The list behind a holy-site number shows those sites and leads into each.
    listing = _get(owner, f"{businesses}?type={site.business_type.slug}&deity={site.deity.slug}")
    assert reverse("world:business_detail", args=[town.pk, site.pk]) in listing

    top = Person.objects.filter(settlement=town, character_class__isnull=False).order_by("-level", "index").first()
    link = reverse("world:person_detail", args=[town.pk, top.number])
    assert f'href="{link}" title="The highest-level character of this class">{top.level}<' in html

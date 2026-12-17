"""Organized groups (engine/organizations.py, world/organizations.py,
world/organization_views.py)."""
from collections import Counter

import pytest
from django.urls import reverse

from engine.organizations import RANKS, _get_along, assign_ranks, plan
from engine.rng import make_rng

# --- The engine -------------------------------------------------------------------------


def _person(cls="fighter", level=1, alignment="N", work=None, busy=False, age_group="adult"):
    return {"class": cls, "level": level, "alignment": alignment, "work": work, "busy": busy, "age_group": age_group,
            "family": "Stone"}


def test_ranks_follow_the_size_of_a_company_and_suit_class_and_level():
    people = {i: _person("warrior", 1) for i in range(70)}
    people[5] = _person("fighter", 9)
    people[6] = _person("cleric", 4)
    people[7] = _person("expert", 3)
    people[8] = _person("ranger", 4)
    ranks = assign_ranks(make_rng(1, "t"), "mercenaries", list(people), people)
    counts = Counter(ranks.values())
    assert ranks[5] == "captain"
    assert counts["lieutenant"] == 2 and counts["paymaster"] == 1 and counts["chaplain"] == 1
    assert counts["sergeant"] == 7 and counts["quartermaster"] == 1 and counts["healer"] == 1
    assert ranks[6] in ("chaplain", "healer") and ranks[8] in ("scout-captain", "lieutenant")
    small = assign_ranks(make_rng(1, "t"), "mercenaries", list(range(12)), people)
    assert Counter(small.values()) == Counter({"captain": 1, "second": 1, "mercenary": 10})


def test_parties_get_along_and_ranks_exist_for_every_kind():
    assert _get_along("LG", "NG") and _get_along("N", "CE") and _get_along("N", "CN")
    assert not _get_along("LG", "CE") and not _get_along("LG", "NE")
    assert set(RANKS) == {"mercenaries", "watch", "criminals", "adventurers"}


def _town():
    people = {}
    for i in range(400):
        cls = ("warrior", "fighter", "rogue", "cleric", "wizard", "commoner", "expert", "ranger")[i % 8]
        people[i] = _person(cls, 1 + i % 6, ("LG", "NG", "N", "CN", "NE", "LN")[i % 6])
    businesses = {("watch-houses", 1): {"type": "watch-houses", "staff": [300, 301, 302, 303, 304, 305]},
                  ("watch-houses", 2): {"type": "watch-houses", "staff": [306, 307, 308, 309]},
                  ("mercenary-companies", 1): {"type": "mercenary-companies", "staff": list(range(310, 322))},
                  ("thieves-guilds", 1): {"type": "thieves-guilds", "staff": list(range(322, 330))},
                  ("inns", 1): {"type": "inns", "staff": [330]}}
    for key, business in businesses.items():
        for i in business["staff"]:
            people[i]["work"] = key
    return people, businesses


def test_groups_start_at_a_small_city_and_criminals_are_opt_in():
    people, businesses = _town()
    assert plan(1, "Large town", "Ost", people, businesses, True) == []
    groups = plan(1, "Small city", "Ost", people, businesses)
    kinds = Counter(group["kind"] for group in groups)
    assert kinds["watch"] == 1 and kinds["mercenaries"] == 1 and kinds["adventurers"] >= 1 and not kinds["criminals"]
    with_crime = plan(1, "Small city", "Ost", people, businesses, True)
    assert Counter(group["kind"] for group in with_crime)["criminals"] == 1
    assert plan(1, "Small city", "Ost", people, businesses, True) == with_crime  # reproducible
    seen = Counter(index for group in with_crime for index in group["members"])
    assert max(seen.values()) == 1  # nobody is in two groups
    watch = next(group for group in with_crime if group["kind"] == "watch")
    assert set(watch["members"]) == set(range(300, 310))
    assert Counter(watch["members"].values())["captain"] == 2  # one per watch house
    crooks = next(group for group in with_crime if group["kind"] == "criminals")
    assert all(people[i]["alignment"][0] != "L" for i in crooks["members"] if people[i]["work"] is None)
    for group in with_crime:
        if group["kind"] == "adventurers":
            party = list(group["members"])
            assert 3 <= len(party) <= 6 and group["base"] == ("inns", 1)
            assert max(people[i]["level"] for i in party) - min(people[i]["level"] for i in party) <= 4
            assert all(_get_along(people[a]["alignment"], people[b]["alignment"]) for a in party for b in party)
            assert all(people[i]["work"] is None and not people[i]["busy"] for i in party)


# --- Stored -------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def city(make_town, django_db_blocker):
    from world.generation import generate_people

    town = make_town("Ostburg", 5500, 21, generate=False, parameters={"militarization": 70})
    with django_db_blocker.unblock():
        town.criminal_groups = True
        town.save()
        generate_people(town)
    return town


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


@pytest.mark.django_db
def test_a_small_city_has_its_groups_and_their_members_live_there(owner_client, city):
    from world.models import Organization, Person

    kinds = set(city.organizations.values_list("kind", flat=True))
    assert {"watch", "criminals"} <= kinds
    for group in city.organizations.all():
        members = Person.records.filter(organization=group)
        assert members.exists() and all(p.presence == "resident" for p in members)
        assert all(p.organization_rank for p in members)
    watch = city.organizations.get(kind=Organization.Kind.WATCH)
    commander = watch.members.get(organization_rank="commander")
    assert commander.level >= max(watch.members.values_list("level", flat=True)) - 4
    page = owner_client.get(reverse("world:organization_detail", args=[city.pk, watch.number])).content.decode()
    assert watch.name in page and commander.full_name in page
    person = owner_client.get(reverse("world:person_detail", args=[city.pk, commander.number])).content.decode()
    assert "Commander of the watch" in person and watch.name in person
    listing = owner_client.get(reverse("world:organization_list", args=[city.pk])).content.decode()
    assert watch.name in listing
    base = owner_client.get(reverse("world:business_detail", args=[city.pk, watch.base.pk]))
    assert "Home of" in base.content.decode() and watch.name in base.content.decode()
    assert "Organizations" in owner_client.get(reverse("world:settlement_detail", args=[city.pk])).content.decode()
    # The watch wears the town's colours; nobody else does.
    from world.looks import livery, looks_of

    assert livery(commander)["rank"] == "commander" and looks_of(commander)["livery"]["arms"]
    other = Person.records.filter(settlement=city, organization__isnull=True, offices__isnull=True, presence="resident").first()
    assert livery(other) is None
    # The holders of official positions wear the colours as well (engine/regalia.py).
    from world.models import Office

    held = Office.objects.filter(settlement=city, holder__isnull=False, holder__organization__isnull=True)
    official = next(o.holder for o in held if o.role.slug in ("mayor", "lord-mayor", "town-clerk", "magistrate", "city-council", "garrison-commander"))
    worn = looks_of(official)["livery"]
    assert worn["office"]["kind"] in ("chain", "stole", "judge", "gown", "sash") and worn["arms"]
    assert not looks_of(official)["accessories"] or all(item["kind"] != "office" for item in looks_of(official)["accessories"])


@pytest.mark.django_db
def test_a_group_can_be_edited_by_its_owner_only(owner_client, client, city, django_user_model):
    from world.models import Person

    group = city.organizations.exclude(kind="watch").first()
    member = group.members.order_by("index").last()
    outsider = Person.objects.filter(settlement=city, organization__isnull=True).first()
    data = {"name": "The Renamed", "base": "", "add": outsider.number, "add_rank": "member"}
    for person in group.members.all():
        data[f"rank_{person.pk}"] = person.organization_rank
    data[f"drop_{member.pk}"] = "on"
    url = reverse("world:organization_edit", args=[city.pk, group.number])
    stranger = django_user_model.objects.create_user("stranger", password="x")
    client.force_login(stranger)
    assert client.post(url, data).status_code == 404
    owner_client.force_login(city.owner)
    assert owner_client.post(url, data).status_code == 302
    group.refresh_from_db()
    assert group.name == "The Renamed" and group.edited
    assert Person.objects.get(pk=member.pk).organization is None
    assert Person.objects.get(pk=outsider.pk).organization == group
    bad = dict(data, add=99999)
    assert owner_client.post(url, bad).status_code == 200  # nobody of that number: the form again


@pytest.mark.django_db
def test_groups_travel_with_the_settlement(city):
    from world.transfer import import_settlement, read_upload, settlement_zip
    from django.core.files.uploadedfile import SimpleUploadedFile

    data = settlement_zip(city)
    copy, _report = import_settlement(city.owner, read_upload(SimpleUploadedFile("town.zip", data)))
    assert copy.criminal_groups
    assert sorted(copy.organizations.values_list("name", "kind")) == sorted(city.organizations.values_list("name", "kind"))
    for group in city.organizations.all():
        other = copy.organizations.get(number=group.number)
        assert sorted(other.members.values_list("index", "organization_rank")) == sorted(
            group.members.values_list("index", "organization_rank"))


# --- Signs (engine/org_arms.py) ---------------------------------------------------------


def test_a_groups_sign_follows_its_kind_and_name():
    from engine import org_arms

    boars = org_arms.design(3, 1, "mercenaries", "The Black Boars")
    assert boars["form"] == "banner" and boars["arms"]["charge"] == "boar" and boars["arms"]["tincture"] == "sable"
    assert org_arms.design(3, 1, "mercenaries", "The Black Boars") == boars
    assert org_arms.design(3, 2, "adventurers", "The Bold Lanterns")["arms"]["charge"] == "flame"
    party = org_arms.design(3, 2, "adventurers", "Mara's Fellowship", ["arcanist", "arcanist", "leader"])
    assert party["form"] == "badge" and party["arms"]["charge"] == "book"
    rats = org_arms.design(3, 4, "criminals", "The Rusty Rats")
    assert rats["form"] == "mark" and rats["mark"] == "rat"
    assert org_arms.design(3, 5, "watch", "The Ostburg Watch") is None
    assert set(org_arms.MARK_PATHS) == set(org_arms.MARKS) == set(org_arms.MARK_WORDS)
    for kind, name in (("mercenaries", "The Free Company"), ("adventurers", "The Lost Seekers"), ("criminals", "The Nameless Kin")):
        for number in range(1, 12):
            sign = org_arms.design(9, number, kind, name)
            svg = org_arms.svg(sign)
            assert svg.startswith("<svg") and "NaN" not in svg and org_arms.words(sign)


@pytest.mark.django_db
def test_signs_show_on_the_group_page_and_on_members(owner_client, city):
    from world.looks import livery
    from world.models import Organization
    from world.organizations import members

    company = city.organizations.filter(kind=Organization.Kind.MERCENARIES).first()
    page = owner_client.get(reverse("world:organization_detail", args=[city.pk, company.number])).content.decode()
    assert "sign.svg" in page and "standard" in page
    picture = owner_client.get(reverse("world:organization_sign_svg", args=[city.pk, company.number]))
    assert picture.status_code == 200 and picture["Content-Type"] == "image/svg+xml"
    from world.looks import regalia_of

    # An office (the captain may sit on the council) comes before the company's badge.
    member = next(p for p in members(company) if regalia_of(p) is None)
    worn = livery(member)
    assert worn["sign"]["form"] == "banner" and worn["arms"] == worn["sign"]["arms"]
    watch = city.organizations.get(kind=Organization.Kind.WATCH)
    assert owner_client.get(reverse("world:organization_sign_svg", args=[city.pk, watch.number])).status_code == 404

"""Guilds: which trades have one, who is its master, where it shows; the
role names; the d20 buttons on the character sheet."""
import json
import random

import pytest
from django.urls import reverse

from engine.guilds import (
    MIN_SIZE, active_guilds, choose_masters, guild_of_types, validate_guild, with_guild_skill,
)
from rules.management.commands.load_srd import DATA_DIR
from world.models import Business, Office, Person

CATALOG = {
    "smiths": {"businesses": ["blacksmiths", "locksmiths"], "minimum": 3},
    "bakers": {"businesses": ["bakers"], "minimum": 2},
}


def test_a_guild_needs_enough_businesses_and_a_small_town():
    counts = {"blacksmiths": 2, "locksmiths": 1, "bakers": 1}
    assert active_guilds(CATALOG, counts, MIN_SIZE) == ["smiths"]
    assert active_guilds(CATALOG, counts, "Village") == []
    assert guild_of_types(CATALOG, ["smiths"]) == {"blacksmiths": "smiths", "locksmiths": "smiths"}


def test_masters_are_owners_and_nobody_masters_two_guilds():
    owned = {"smiths": [(1, 0), (2, 2)], "bakers": [(2, 0), (3, -2)]}
    candidates = {1: {"level": 1, "age_group": "adult"}, 2: {"level": 8, "age_group": "old"},
                  3: {"level": 2, "age_group": "middle"}}
    for seed in range(20):
        masters = choose_masters(random.Random(seed), CATALOG, ["smiths", "bakers"], owned, candidates)
        assert masters["smiths"] in (1, 2)
        assert masters["bakers"] in (2, 3)
        assert masters["smiths"] != masters["bakers"]
    assert choose_masters(random.Random(1), CATALOG, ["smiths"], {}, {}) == {"smiths": None}


def test_the_guild_skill_becomes_the_second_profession_skill():
    assert with_guild_skill(["Craft (blacksmithing)", "Appraise"], "Profession (merchant)") == \
        ["Craft (blacksmithing)", "Profession (merchant)", "Appraise"]
    assert with_guild_skill(["Profession (merchant)"], "Profession (merchant)") == ["Profession (merchant)"]


def test_the_guild_data_is_valid_and_each_trade_has_one_guild_at_most():
    guilds = json.loads((DATA_DIR / "guilds.json").read_text(encoding="utf-8"))
    businesses = {b["slug"] for b in json.loads((DATA_DIR / "businesses.json").read_text(encoding="utf-8"))}
    seen = []
    for guild in guilds:
        validate_guild(guild, businesses)
        seen += guild["businesses"]
    assert len(seen) == len(set(seen))
    with pytest.raises(ValueError):
        validate_guild({"businesses": ["bakers"], "skill": "Baking"})


def test_roles_have_distinct_names():
    roles = json.loads((DATA_DIR / "roles.json").read_text(encoding="utf-8"))
    names = [role["name"].lower() for role in roles]
    assert len(names) == len(set(names))
    by_slug = {role["slug"]: role for role in roles}
    assert by_slug["monster-warden"]["name"] != "Monster Warden"
    assert by_slug["market-master"]["successor"] == "master-of-the-markets"


# --- in a generated settlement ---------------------------------------------------------

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Guildford", 2500, 23)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_each_guild_has_one_guildmaster_seat_held_by_an_owner_with_its_skill(town):
    seats = Office.objects.filter(settlement=town, role__slug="guildmaster").select_related("guild", "holder")
    assert seats.exists()
    assert all(seat.guild for seat in seats)
    assert len({seat.guild_id for seat in seats}) == seats.count()
    for seat in seats:
        if seat.holder is None:
            continue
        owned = set(Business.objects.filter(owner=seat.holder).values_list("business_type__slug", flat=True))
        assert owned & set(seat.guild.businesses)
        assert seat.holder.skills.get(seat.guild.skill, 0) > 0, (seat.guild.skill, seat.holder.skills)
        assert seat.title == f"Guildmaster ({seat.guild.name})"


def test_the_business_page_names_its_guild_and_master(owner_client, town):
    seat = Office.objects.filter(settlement=town, role__slug="guildmaster", holder__isnull=False) \
        .select_related("guild", "holder").first()
    business = Business.objects.filter(settlement=town, business_type__slug__in=seat.guild.businesses).first()
    html = owner_client.get(reverse("world:business_detail", args=[town.pk, business.pk])).content.decode()
    assert seat.guild.name.replace("'", "&#x27;") in html
    assert seat.holder.full_name in html
    outside = Business.objects.filter(settlement=town, business_type__slug="shrines").first()
    if outside:
        html = owner_client.get(reverse("world:business_detail", args=[town.pk, outside.pk])).content.decode()
        assert "Guildmaster:" not in html


def test_the_person_page_names_the_guild(owner_client, town):
    seat = Office.objects.filter(settlement=town, role__slug="guildmaster", holder__isnull=False) \
        .select_related("guild", "holder").first()
    html = owner_client.get(reverse("world:person_detail", args=[town.pk, seat.holder.number])).content.decode()
    assert seat.guild.name.replace("'", "&#x27;") in html


def test_no_guilds_in_a_village(make_town):
    village = make_town("Littleguild", 600, 23)
    assert not Office.objects.filter(settlement=village, guild__isnull=False).exists()


def test_the_sheet_has_d20_buttons_for_every_roll(owner_client, town):
    person = Person.objects.filter(settlement=town, level__gte=3).first()
    html = owner_client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    # Six abilities, three saves, initiative, grapple, at least one attack, the skills.
    assert html.count('class="d20-button"') >= 6 + 3 + 2 + 1 + 5
    assert 'data-label="Fortitude"' in html
    assert "js/dice.js" in html


def test_the_guild_list_page(member_client, srd_loaded):
    html = member_client.get(reverse("rules:guild_list")).content.decode()
    assert "Smiths" in html and "Craft (blacksmithing)" in html

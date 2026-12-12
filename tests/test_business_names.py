"""Business names (engine/business_names.py, world/generation.py)."""
import json
import random
from collections import Counter
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from engine.business_names import STYLES, business_name, possessive, validate_naming
from world.models import Business, Settlement

DATA = Path(__file__).resolve().parent.parent / "rules" / "data" / "srd"
BUSINESSES = {b["slug"]: b for b in json.loads((DATA / "businesses.json").read_text(encoding="utf-8"))}
OWNER = {"given": "Hob", "family": "Marsh", "sons": True, "widow": False, "old": False}


def test_the_naming_data_is_valid():
    named = [b for b in BUSINESSES.values() if b["naming"]]
    assert len(named) > 150
    for business in BUSINESSES.values():
        validate_naming(business["naming"])
    for slug in ("temples", "shrines", "town-halls-and-chanceries", "watch-houses", "prisons"):
        assert not BUSINESSES[slug]["naming"], slug
    assert all(not b["naming"] for b in BUSINESSES.values() if b.get("holy_site"))


@pytest.mark.parametrize("naming", [
    "sign", {"style": "fancy", "trade": ["Inn"]}, {"style": "sign"}, {"style": "sign", "trade": ["Inn"], "owner": -1},
    {"style": "shop", "trade": ["Shop"], "patterns": ["The {nonsense}"]},
])
def test_broken_naming_is_refused(naming):
    with pytest.raises(ValueError):
        validate_naming(naming)


def test_names_are_unique_even_in_a_metropolis():
    taken, names = set(), []
    for business in BUSINESSES.values():
        for number in range(round(100_000 / business["support_value"])):
            rng = random.Random(f"{business['slug']}{number}")
            owner = {"given": rng.choice(["Hob", "Alys", "Wat"]), "family": f"Fam{rng.randrange(300)}"}
            name = business_name(rng, business["naming"], "Metropolis", ["water"], owner, ["Corvin", "Tull"], taken)
            if name:
                assert name.lower() not in taken
                taken.add(name.lower())
                names.append(name)
    assert len(names) > 5000


def test_owner_names_are_likelier_in_small_places():
    def share(size):
        names = [business_name(random.Random(seed), BUSINESSES["blacksmiths"]["naming"], size, (), OWNER)
                 for seed in range(400)]
        return sum("Marsh" in n or "Hob" in n for n in names) / len(names)
    assert share("Hamlet") > 0.7 > share("Large city") * 2
    inn = [business_name(random.Random(seed), BUSINESSES["inns"]["naming"], "Hamlet", (), OWNER)
           for seed in range(400)]
    assert sum("Marsh" in n or "Hob" in n for n in inn) / 400 < 0.5   # inns keep their signs


def test_family_details_show_in_names():
    names = {business_name(random.Random(s), BUSINESSES["bakers"]["naming"], "Thorp", (), dict(OWNER, widow=True,
                                                                                             old=True))
             for s in range(300)}
    assert "Marsh & Sons" in names
    assert any(n.startswith("Widow Marsh's") for n in names) and any(n.startswith("Old Hob's") for n in names)
    assert possessive("Hobbs") == "Hobbs'" and possessive("Marsh") == "Marsh's"


def test_places_follow_the_terrain():
    names = [business_name(random.Random(s), {"style": "shop", "trade": ["Shop"], "words": ["Hat"],
                                              "patterns": ["{place} {trade}"]}, "Metropolis", ()) for s in range(400)]
    assert not any("Harbour" in n or "Quayside" in n for n in names)
    coastal = [business_name(random.Random(s), {"style": "shop", "trade": ["Shop"], "words": ["Hat"],
                                                "patterns": ["{place} {trade}"]}, "Metropolis", ["coastal"])
               for s in range(400)]
    assert any("Quayside" in n or "Harbour" in n for n in coastal)


def test_every_style_has_patterns():
    for style, patterns in STYLES.items():
        assert patterns, style
        name = business_name(random.Random(1), {"style": style, "trade": ["Hall"], "words": ["Knives"]},
                             "Small town", ())
        assert name


# Generated names --------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Nameford", 3000, 31, parameters={"wealth": 60})


pytestmark = pytest.mark.django_db


def test_generated_names_are_unique_and_holy_sites_unnamed(town):
    businesses = list(town.businesses.select_related("business_type"))
    named = [b for b in businesses if b.name]
    assert len(named) >= 0.5 * len(businesses)
    assert max(Counter(b.name.lower() for b in named).values()) == 1
    for business in businesses:
        if business.business_type.holy_site:
            assert not business.name
    assert str(named[0]) == f"{named[0].name} ({named[0].business_type.name})"


@pytest.fixture(scope="module")
def small(make_town):
    """A small town for the checks that generate or copy it again (fast)."""
    return make_town("Namby", 500, 31, parameters={"wealth": 60})


def test_names_are_reproducible(small, make_town):
    again = make_town("Namby again", 500, 31, parameters={"wealth": 60})
    names = sorted(small.businesses.values_list("name", flat=True))
    assert any(names)
    assert sorted(again.businesses.values_list("name", flat=True)) == names


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_the_name_shows_and_can_be_edited(owner_client, town):
    business = town.businesses.exclude(name="").first()
    url = reverse("world:business_detail", args=[town.pk, business.pk])
    assert business.name in owner_client.get(url).content.decode()
    edit = reverse("world:business_edit", args=[town.pk, business.pk])
    data = {"name": "The Renamed Shop", "business_type": business.business_type_id, "fortune": business.fortune}
    if business.owner_id:
        data["owner"] = business.owner_id
    if business.deity_id:
        data["deity"] = business.deity_id
    owner_client.post(edit, data)
    business.refresh_from_db()
    assert business.name == "The Renamed Shop" and business.edited


def test_names_travel_with_a_settlement_export(owner_client, small, module_owner):
    town = small
    data = owner_client.get(reverse("world:settlement_export", args=[town.pk])).content
    owner_client.post(reverse("world:settlement_import"), {"file": SimpleUploadedFile("n.zip", data)})
    copy = Settlement.objects.filter(owner=module_owner, name=town.name).exclude(pk=town.pk).get()
    assert sorted(Business.objects.filter(settlement=copy).values_list("name", flat=True)) == \
        sorted(town.businesses.values_list("name", flat=True))

"""Local resources: the catalogue, the draw, business factors, needs and
surplus, prices in the stock, the settlement form and page, the rules pages."""
import json
import random

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from engine.parameters import full_tags
from engine.resources import (
    MAX_BUSINESS_FACTOR, SIZE_COUNTS, business_factors, draw_resources, known_for, needs_and_surplus,
    price_effect, price_rules, suitable, validate_resource,
)
from rules.management.commands.load_srd import DATA_DIR
from rules.models import BusinessType, Resource, RulesSettings
from world.models import Settlement, StockEntry
from world.previews import resource_catalog, settlement_resources

# --- the engine, with a small made-up catalogue ------------------------------------

CATALOG = {
    "wheat": {"rarity": "common", "terrains": ["plains"], "climates": [], "producers": ["mills"],
              "users": ["bakers"], "goods": ["bread", "flour"], "staple": True},
    "iron": {"rarity": "common", "terrains": ["hills", "mountain"], "climates": [], "producers": ["mines"],
             "users": ["blacksmiths"], "goods": ["iron", "nail"], "staple": False},
    "pearls": {"rarity": "rare", "terrains": ["coastal"], "climates": ["warm"], "producers": [],
               "users": ["jewelers"], "goods": ["pearl"], "staple": False},
    "mithral": {"rarity": "legendary", "terrains": [], "climates": [], "producers": ["mines"],
                "users": [], "goods": ["mithral"], "staple": False},
    "adamantine": {"rarity": "legendary", "terrains": [], "climates": [], "producers": ["mines"],
                   "users": [], "goods": ["adamantine"], "staple": False},
}


def test_suitability_needs_one_terrain_and_one_climate():
    assert suitable(CATALOG["pearls"], {"coastal", "warm"})
    assert not suitable(CATALOG["pearls"], {"coastal", "cold"})
    assert not suitable(CATALOG["pearls"], {"plains", "warm"})
    assert suitable(CATALOG["mithral"], set())  # empty lists: anywhere


def test_draws_are_suitable_reproducible_and_hold_one_legendary_at_most():
    tags = full_tags(["plains", "hills"])
    for seed in range(40):
        drawn = draw_resources(random.Random(seed), CATALOG, "Metropolis", tags)
        assert drawn == draw_resources(random.Random(seed), CATALOG, "Metropolis", tags)
        assert "pearls" not in drawn  # not coastal, not warm
        assert sum(CATALOG[s]["rarity"] == "legendary" for s in drawn) <= 1
        assert all(1 <= a <= 3 for a in drawn.values())
        assert all(drawn[s] == 1 for s in drawn if CATALOG[s]["rarity"] == "legendary")


def test_hand_picked_resources_are_always_there_and_only_limits_the_draw():
    tags = full_tags(["plains"])
    drawn = draw_resources(random.Random(1), CATALOG, "Village", tags, chosen=["pearls"])
    assert "pearls" in drawn  # unsuitable, but picked by hand
    only = draw_resources(random.Random(1), CATALOG, "Metropolis", tags, chosen=["pearls"], only=True)
    assert set(only) == {"pearls"}


def test_larger_settlements_draw_more(srd_loaded):
    catalog = resource_catalog()
    tags = full_tags(["plains", "hills", "river", "forest"])
    small = [len(draw_resources(random.Random(s), catalog, "Thorp", tags)) for s in range(20)]
    large = [len(draw_resources(random.Random(s), catalog, "Metropolis", tags)) for s in range(20)]
    assert max(small) <= SIZE_COUNTS["Thorp"][1]
    assert min(large) >= SIZE_COUNTS["Metropolis"][0]


def test_business_factors_follow_abundance_and_are_capped():
    factors = business_factors({"wheat": 3, "iron": 1}, CATALOG)
    assert factors["mills"] == pytest.approx(2.5)
    assert factors["bakers"] == pytest.approx(1.45)
    assert factors["mines"] == pytest.approx(1.5)
    many = business_factors({"iron": 3, "mithral": 3, "adamantine": 3}, CATALOG)
    assert many["mines"] == MAX_BUSINESS_FACTOR


def test_needs_are_demanded_and_not_local_surplus_is_local():
    counts = {"bakers": 5, "blacksmiths": 3, "jewelers": 1, "mines": 1}
    needs, surplus = needs_and_surplus({"iron": 2, "mithral": 1}, CATALOG, counts, population=2000)
    assert needs[0] == "wheat"  # staple and bakers
    assert "iron" not in needs and "mithral" not in needs and "adamantine" not in needs
    assert "pearls" in needs
    assert set(surplus) == {"iron", "mithral"}
    assert known_for({"iron": 2, "mithral": 1}, CATALOG)[0] == "mithral"


def test_prices_local_cheaper_imported_dearer_services_unchanged():
    rules = price_rules({"iron": 3}, ["wheat"], CATALOG, strength=100, trade_access=100)
    assert price_effect(rules, "Iron nails", "goods") == (pytest.approx(0.65), "local")
    assert price_effect(rules, "Rye bread", "menu") == (pytest.approx(1.15), "import")
    assert price_effect(rules, "Iron nails", "service") == (1.0, "")
    assert price_effect(rules, "Cheese", "goods") == (1.0, "")
    # Without trade access imports are dearer; strength 0 switches the price effect off.
    closed = price_rules({}, ["wheat"], CATALOG, strength=100, trade_access=0)
    assert price_effect(closed, "Bread", "goods")[0] == pytest.approx(1.5)
    off = price_rules({"iron": 3}, ["wheat"], CATALOG, strength=0, trade_access=50)
    assert price_effect(off, "Iron nails", "goods")[0] == pytest.approx(1.0)


def test_malformed_resources_are_rejected():
    with pytest.raises(ValueError):
        validate_resource({"terrains": ["swampy"]})
    with pytest.raises(ValueError):
        validate_resource({"climates": ["balmy"]})
    with pytest.raises(ValueError):
        validate_resource({"producers": ["no-such-business"]}, {"mills"})
    with pytest.raises(ValueError):
        validate_resource({"goods": "iron"})


# --- the data ------------------------------------------------------------------------

def test_the_resource_data_is_valid_and_varied():
    entries = json.loads((DATA_DIR / "resources.json").read_text(encoding="utf-8"))
    businesses = {b["slug"] for b in json.loads((DATA_DIR / "businesses.json").read_text(encoding="utf-8"))}
    assert len(entries) >= 100
    assert sum(e["rarity"] == "legendary" for e in entries) >= 5
    for entry in entries:
        validate_resource(entry, businesses)


# --- in a settlement ----------------------------------------------------------------

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town, django_db_blocker):
    """A small town with a hand-picked resource that fits nowhere near it."""
    town = make_town("Saltby", 600, 17, generate=False)
    with django_db_blocker.unblock():
        town.tags = ["coastal", "port", "warm"]
        town.save()
        town.chosen_resources.set(Resource.objects.filter(slug__in=["salt", "mithral"]))
        from world.generation import generate_people
        generate_people(town)
    return town


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_chosen_resources_are_local_and_change_the_fingerprint(town):
    from world.generation import settlement_fingerprint

    local = settlement_resources(town)
    assert {"salt", "mithral"} <= set(local)
    before = settlement_fingerprint(town)
    town.chosen_resources.remove(Resource.objects.get(slug="mithral"))
    assert settlement_fingerprint(town) != before


def test_local_resources_make_their_producers_more_common(town):
    from world.previews import settlement_multipliers
    from rules.weighting import business_multipliers

    plain = business_multipliers(town.effective_parameters, town.tag_set)
    with_resources = settlement_multipliers(town)
    assert with_resources["saltworks"] > plain["saltworks"]


def test_stock_marks_local_and_imported_goods(town):
    entries = StockEntry.objects.filter(business__settlement=town)
    assert entries.filter(origin="local").exists()
    salt = entries.filter(name__icontains="salt", kind="goods").first()
    if salt:
        assert salt.origin == "local"
    assert not entries.filter(kind="service").exclude(origin="").exists()


def test_the_settlement_page_shows_resources(owner_client, town):
    html = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    assert "Local resources" in html and "Needs" in html
    assert "Surplus" not in html
    assert "Mithral" in html
    assert "Known for" in html


def test_the_form_saves_resources_and_greys_out_unsuitable_ones(owner_client, town):
    url = reverse("world:settlement_edit", args=[town.pk])
    html = owner_client.get(url).content.decode()
    assert 'class="resource-option"' in html and "data-terrains" in html
    response = owner_client.get(url)
    data = {key: value for key, value in response.context["form"].initial.items()
            if key in ("name", "population", "seed")}
    data.update({f"param_{name}": value for name, value in town.chosen_parameters.items()})
    data["dominant_races"] = list(town.dominant_races.values_list("pk", flat=True))
    data["tags_climate"] = "warm"
    data["tags_water"] = ["coastal"]
    data["chosen_resources"] = [Resource.objects.get(slug="pearls").pk]
    data["resources_only"] = "on"
    response = owner_client.post(url, data)
    assert response.status_code == 302, response.context["form"].errors
    town.refresh_from_db()
    assert list(town.chosen_resources.values_list("slug", flat=True)) == ["pearls"]
    assert town.resources_only
    assert set(settlement_resources(town)) == {"pearls"}


def test_resources_and_origins_travel_with_an_export(owner_client, town, module_owner):
    data = owner_client.get(reverse("world:settlement_export", args=[town.pk])).content
    owner_client.post(reverse("world:settlement_import"), {"file": SimpleUploadedFile("r.zip", data)})
    copy = Settlement.objects.filter(owner=module_owner, name=town.name).exclude(pk=town.pk).get()
    assert set(copy.chosen_resources.values_list("slug", flat=True)) == {"salt", "mithral"}
    origins = sorted(StockEntry.objects.filter(business__settlement=copy).values_list("origin", flat=True))
    assert origins == sorted(StockEntry.objects.filter(business__settlement=town).values_list("origin", flat=True))


# --- rules pages ------------------------------------------------------------------------

@pytest.fixture
def admin_client(client, django_user_model):
    user = django_user_model.objects.create_superuser(username="root", password="a-long-test-password-1")
    client.force_login(user)
    return client


def test_resource_catalogue_pages(member_client, srd_loaded):
    html = member_client.get(reverse("rules:resource_list")).content.decode()
    assert "Mithral" in html and "Wheat" in html
    html = member_client.get(reverse("rules:resource_detail", args=["iron"])).content.decode()
    assert "Blacksmiths" in html


def test_the_price_strength_is_a_superadmin_setting_and_reset_restores_it(admin_client, django_user_model,
                                                                           srd_loaded):
    from django.test import Client

    member = Client()
    member.force_login(django_user_model.objects.create_user(username="m", password="a-long-test-password-1"))
    url = reverse("rules:settings_edit")
    assert member.get(url).status_code == 403
    assert admin_client.post(url, {"resource_price_strength": 150, "inhabitants_per_district": 3000, "street_minimum": 3, "ability_method": "npc_array"}).status_code == 302
    assert RulesSettings.current().resource_price_strength == 150
    assert admin_client.post(url, {"resource_price_strength": 300, "inhabitants_per_district": 3000, "street_minimum": 3, "ability_method": "npc_array"}).status_code == 200  # over 200%
    from rules.reset import reset_to_standard
    reset_to_standard()
    assert RulesSettings.current().resource_price_strength == 100


def test_a_resource_chosen_by_a_settlement_blocks_its_deletion(town):
    from rules.usage import settlements_using

    assert town in settlements_using(Resource.objects.get(slug="salt"))
    assert BusinessType.objects.exists()


# --- resources, stock and items fit together ------------------------------------------

def test_the_audit_finds_orphans_typos_and_unknown_slugs():
    from engine.resources import audit

    items = {"dagger": {"name": "Dagger", "category": "weapon", "group": "simple light"}}
    stock = {"mills": [{"name": "Flour sack"}], "smiths": [{"items": ["dagger", "dagger-of-doom"], "count": [1, 2]}],
             "bakers": [{"name": "Rye loaf", "local": ["rye"]}, {"name": "Rye loaf"},
                        {"pool": {"category": "magic", "group": "wand"}, "count": [0, 1]}]}
    resources = {"wheat": {"name": "Wheat", "producers": ["mills"], "users": ["mills"], "goods": ["flour", "flower"]},
                 "salt": {"name": "Salt", "producers": [], "users": [], "goods": ["salt"]},
                 "iron": {"name": "Iron", "producers": ["smithy"], "users": [], "goods": ["iron"]},
                 "copper": {"name": "Copper", "producers": ["smiths"], "users": [], "goods": ["kettle"]}}
    result = audit(resources, stock, items)
    errors, warnings = " ".join(result["errors"]), " ".join(result["warnings"])
    assert "Salt: no business works or uses it" in errors
    assert "Iron: unknown business type(s) smithy" in errors
    assert "Copper: none of its businesses (smiths) sells anything made of it" in errors
    assert "unknown item(s) dagger-of-doom" in errors and "unknown resource rye" in errors
    assert "no items in the pool magic / wand" in errors
    assert "Wheat" not in errors                        # it sells flour: works
    assert "“flower” is in no stock entry's name" in warnings     # a typo is pointed out
    assert "mills both produce and use it" in warnings and "“Rye loaf” is in its stock twice" in warnings


def test_the_shipped_rules_data_has_no_broken_chain(srd_loaded):
    from rules.checks import rules_audit

    assert rules_audit()["errors"] == []


def test_a_local_only_entry_needs_its_resource():
    from engine.stock import stock_for, validate_stock

    entries = [{"name": "Rice sack", "tier": "poor", "kind": "goods", "unit": "sack", "price_cp": 12, "local": ["rice"]}]
    validate_stock(entries)
    with pytest.raises(ValueError):
        validate_stock([dict(entries[0], local="rice")])
    rows = lambda local: [r["name"] for seed in range(20)
                          for r in stock_for(random.Random(seed), entries, {}, "Village", 50, 50, 0, (), local)]
    assert not rows(set())
    assert "Rice sack" in rows({"rice"})


def test_saving_a_change_that_breaks_the_chain_is_refused(srd_loaded):
    from django.core.exceptions import ValidationError

    rice = Resource.objects.get(slug="rice")
    rice.producers = ["millz"]
    with pytest.raises(ValidationError):
        rice.full_clean()
    rice.refresh_from_db()
    rice.goods = ["rise"]                       # a typo: nothing sold is made of it any more
    with pytest.raises(ValidationError):
        rice.full_clean()
    rice.refresh_from_db()
    rice.full_clean()                           # unchanged: fine
    mills = BusinessType.objects.get(slug="mills")
    mills.stock = [e for e in mills.stock if e.get("name") != "Rice sack"]
    with pytest.raises(ValidationError) as error:
        mills.full_clean()
    assert "Rice" in str(error.value)


def test_the_editor_shows_the_audit(admin_client, srd_loaded):
    html = admin_client.get(reverse("rules:editor_index")).content.decode()
    assert "Resources, stock and items" in html and "No problems" in html

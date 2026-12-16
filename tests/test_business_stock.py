"""Business stock: the catalogue data, the engine's choices and prices, the
generated stock and the pages (engine/stock.py, world/generation.py)."""
import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from engine.stock import (
    FORTUNES, SIZE_GP_LIMIT, business_fortune, round_price, stock_for, tier_chances, validate_stock,
)
from world.models import Business, Settlement, StockEntry

DATA = Path(__file__).resolve().parent.parent / "rules" / "data" / "srd"
BUSINESSES = {b["slug"]: b for b in json.loads((DATA / "businesses.json").read_text(encoding="utf-8"))}
CATALOG = {i["slug"]: i for name in ("items.json", "magic_items.json")
           for i in json.loads((DATA / name).read_text(encoding="utf-8"))}


def stock(slug, size="Small town", wealth=50, magic=50, fortune=0, seed=1):
    return stock_for(random.Random(seed), BUSINESSES[slug]["stock"], CATALOG, size, wealth, magic, fortune)


# The data ------------------------------------------------------------------------

def test_every_business_type_has_valid_stock():
    for slug, business in BUSINESSES.items():
        assert business["stock"], slug
        validate_stock(business["stock"])
        for entry in business["stock"]:
            for item in entry.get("items", []):
                assert item in CATALOG, (slug, item)


def test_shared_profiles_were_made_specific():
    """The user's file gave hatmakers tunics and prisons full plate."""
    names = {slug: {e["name"] for e in b["stock"] if "name" in e} for slug, b in BUSINESSES.items()}
    assert "Homespun tunic" not in names["hatmakers"] and "Felt hat" in names["hatmakers"]
    assert "Full plate commission" not in names["prisons"]
    assert not any("This is the plain local version" in e.get("description", "")
                   for b in BUSINESSES.values() for e in b["stock"])
    assert any("items" in e for e in BUSINESSES["weaponsmiths"]["stock"])


@pytest.mark.parametrize("stock_list", [
    "not a list",
    [{"name": "Hat", "tier": "cheap", "kind": "goods", "price_cp": 1}],
    [{"name": "Hat", "tier": "poor", "kind": "hats", "price_cp": 1}],
    [{"name": "Hat", "tier": "poor", "kind": "goods", "price_cp": -1}],
    [{"items": ["dagger"], "count": [3, 1]}],
    [{"pool": {"category": "magic"}, "count": [1, 2]}],
    [{"count": [1, 2]}],
    [{"name": "Toll", "tier": "poor", "kind": "fee", "price_cp": 1, "from": "Big town"}],
])
def test_broken_stock_is_refused(stock_list):
    with pytest.raises(ValueError):
        validate_stock(stock_list)


# The engine ----------------------------------------------------------------------

def test_no_goods_above_the_dmg_gp_limit():
    for slug in ("jewelers", "magic-shops", "armorers", "weaponsmiths"):
        for size, limit in SIZE_GP_LIMIT.items():
            for row in stock(slug, size=size, wealth=100, fortune=2):
                if row["kind"] != "service":
                    # The listed price is under the limit; the shop's own price
                    # may be a little above it.
                    assert row["price_cp"] <= limit * 100 * 1.2 * 1.15 * 1.2, (slug, size, row)


def test_two_businesses_of_a_kind_differ():
    first, second = stock("tailors", seed=1), stock("tailors", seed=2)
    assert [(r["name"], r["price_cp"]) for r in first] != [(r["name"], r["price_cp"]) for r in second]


def test_wealth_size_and_fortune_raise_the_finer_tiers():
    assert tier_chances("Metropolis", 50, 0)["rich"] > tier_chances("Village", 50, 0)["rich"]
    assert tier_chances("Small town", 90, 0)["rich"] > tier_chances("Small town", 10, 0)["rich"]
    assert tier_chances("Small town", 50, 2)["average"] > tier_chances("Small town", 50, -2)["average"]

    def rich_share(**args):
        rows = [r for seed in range(60) for r in stock("tailors", seed=seed, **args)]
        return sum(r["tier"] == "rich" for r in rows) / len(rows)
    assert rich_share(size="Large city", wealth=80) > rich_share(size="Village", wealth=20)


def test_fortune_follows_wealth_and_staffing():
    def average(wealth, staffing):
        return mean(business_fortune(random.Random(seed), wealth, staffing) for seed in range(400))
    assert average(90, 0.5) > average(10, 0.5) + 0.5
    assert average(50, 1.0) > average(50, 0.0)
    assert set(FORTUNES) == {business_fortune(random.Random(s), 50, 0.5) for s in range(400)}


def test_prices_follow_wealth_and_fortune():
    def total(**args):
        return sum(r["price_cp"] for seed in range(40) for r in stock("bakers", seed=seed, **args)
                   if r["name"] == "Loaf of bread")
    assert total(wealth=90) > total(wealth=10)
    assert round_price(7) == 7 and round_price(347) == 350 and round_price(3456) == 3450
    assert round_price(34567) == 34600 and round_price(0) == 0


def test_masterwork_and_magic_draws():
    rows = [r for seed in range(30) for r in stock("weaponsmiths", size="Large city", seed=seed)]
    masterwork = [r for r in rows if r["masterwork"]]
    assert masterwork and all(r["name"].startswith("Masterwork") and r["price_cp"] > 25000 for r in masterwork)
    assert all(r["item"] in CATALOG for r in rows if r["item"])

    def magic_count(magic):
        return sum(r["kind"] == "magic" for seed in range(20)
                   for r in stock("magic-shops", size="Large city", magic=magic, seed=seed))
    assert magic_count(100) > magic_count(10)


def test_a_failing_shop_still_has_something():
    for seed in range(30):
        assert len(stock("hatmakers", size="Thorp", wealth=0, fortune=-2, seed=seed)) >= 3
    sold_out = [r for seed in range(40) for r in stock("tailors", fortune=-2, seed=seed)
                if r["quantity"] == 0]
    assert sold_out


# Official fees --------------------------------------------------------------------

OFFICES = ["town-halls-and-chanceries", "courts-of-law", "tax-and-customs-offices", "toll-houses",
           "harbour-offices", "guild-halls", "prisons", "watch-houses", "gatehouses-and-watchtowers",
           "militia-halls"]


def test_offices_have_their_own_fees():
    for slug in OFFICES:
        names = {e["name"] for e in BUSINESSES[slug]["stock"] if e.get("kind") == "fee"}
        assert len(names) >= 2, slug
    # The shared notarial profile is gone from the offices (notaries keep it).
    assert not any(e.get("name") == "Complex legal proceeding" for e in BUSINESSES["toll-houses"]["stock"])
    assert any(e.get("name") == "Complex legal proceeding" for e in BUSINESSES["notaries"]["stock"])
    toll = {e["name"]: e for e in BUSINESSES["toll-houses"]["stock"]}
    assert toll["Road or gate toll"]["price_cp"] == 1  # SRD


def test_fees_are_a_tariff_not_a_shop_price():
    def fees(**kwargs):
        return {r["name"]: r["price_cp"] for r in stock("courts-of-law", size="Large town", **kwargs)
                if r["kind"] == "fee"}
    usual = fees()
    catalogue = {e["name"] for e in BUSINESSES["courts-of-law"]["stock"] if e.get("kind") == "fee"}
    assert set(usual) == catalogue  # always listed
    # The same at every court, however it does; dearer in a wealthier place.
    for seed in range(5):
        for fortune in (-2, 0, 2):
            assert fees(seed=seed, fortune=fortune) == usual
    assert all(fees(wealth=100)[name] >= price for name, price in usual.items())
    assert fees(wealth=100)["Trial fee"] > usual["Trial fee"]
    assert all(r["quantity"] is None for r in stock("courts-of-law", size="Large town") if r["kind"] == "fee")


def test_some_fees_need_a_larger_settlement():
    village = {r["name"] for r in stock("courts-of-law", size="Village")}
    city = {r["name"] for r in stock("courts-of-law", size="Small city")}
    assert "Appeal to a higher court" not in village and "Appeal to a higher court" in city
    assert "Filing a suit" in village


# Generated stock ------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Stockton", 2500, 21, parameters={"wealth": 70})


pytestmark = pytest.mark.django_db


def test_every_business_has_stock_and_a_fortune(town):
    businesses = list(town.businesses.prefetch_related("stock"))
    assert businesses
    with_stock = [b for b in businesses if b.stock.all()]
    assert len(with_stock) >= 0.95 * len(businesses)
    assert len(Counter(b.fortune for b in businesses)) >= 3
    limit = SIZE_GP_LIMIT[town.size_class] * 100
    for entry in StockEntry.objects.filter(business__settlement=town).exclude(kind__in=["service", "fee"]):
        assert entry.price_cp <= limit * 1.7


@pytest.fixture(scope="module")
def small(make_town):
    """A small town for the checks that generate or copy it again (fast)."""
    return make_town("Stockby", 500, 21, parameters={"wealth": 70})


def test_stock_is_reproducible(small, make_town):
    town = small
    again = make_town("Stockby again", 500, 21, parameters={"wealth": 70})

    def snapshot(settlement):
        return sorted((e.business.business_type.slug, e.business.number, e.name, e.price_cp, e.quantity)
                      for e in StockEntry.objects.filter(business__settlement=settlement).select_related(
                          "business__business_type"))
    assert snapshot(town)
    assert snapshot(again) == snapshot(town)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_the_business_page_shows_the_stock(owner_client, town):
    business = Business.objects.filter(settlement=town, stock__isnull=False).distinct().first()
    html = owner_client.get(reverse("world:business_detail", args=[town.pk, business.pk])).content.decode()
    assert "For sale" in html and business.get_fortune_display() in html
    assert business.stock.first().name in html


def test_standing_follows_the_district_and_shapes_the_description(owner_client, town):
    from django.utils.html import escape

    from world.business_looks import premises

    rows = list(Business.objects.filter(settlement=town, district__isnull=False).select_related(
        "district", "business_type", "settlement"))
    wealths = sorted({b.district.wealth for b in rows})
    assert len(wealths) > 1
    rich = [b.standing for b in rows if b.district.wealth == wealths[-1]]
    poor = [b.standing for b in rows if b.district.wealth == wealths[0]]
    assert mean(rich) > mean(poor)
    business = next(b for b in rows if not b.business_type.holy_site and b.business_type.trade_group == "food")
    words = set()
    for standing in (-2, 0, 2):
        business.standing = standing
        words.add(premises(business))
    assert len(words) == 3
    business.standing = 2
    assert "fine fare" in premises(business)
    business.refresh_from_db()
    html = owner_client.get(reverse("world:business_detail", args=[town.pk, business.pk])).content.decode()
    assert escape(premises(business)) in html and business.get_standing_display() in html


def test_fees_are_the_same_at_every_office_of_a_kind(owner_client, town):
    fees = StockEntry.objects.filter(business__settlement=town, kind="fee").select_related(
        "business__business_type")
    assert fees
    tariff = {}
    for entry in fees:
        key = (entry.business.business_type.slug, entry.name)
        assert tariff.setdefault(key, entry.price_cp) == entry.price_cp
    business = fees[0].business
    html = owner_client.get(reverse("world:business_detail", args=[town.pk, business.pk])).content.decode()
    assert "Fees and dues" in html and fees[0].name in html


def test_the_rules_page_shows_the_catalogue_stock(owner_client, srd_loaded):
    html = owner_client.get(reverse("rules:business_detail", args=["weaponsmiths"])).content.decode()
    assert "Stock" in html and "Drawn from the SRD items" in html and "Longsword" in html


def test_the_fortune_can_be_edited(owner_client, town):
    business = town.businesses.first()
    url = reverse("world:business_edit", args=[town.pk, business.pk])
    form = owner_client.get(url).context["form"]
    data = {"business_type": business.business_type_id, "owner": business.owner_id or "",
            "deity": business.deity_id or "", "fortune": 2,
            "staff": [p.pk for p in form.initial.get("staff", [])] if form.initial.get("staff") else []}
    owner_client.post(url, {k: v for k, v in data.items() if v != ""})
    business.refresh_from_db()
    assert business.fortune == 2


def test_stock_travels_with_a_settlement_export(owner_client, small, module_owner):
    town = small
    data = owner_client.get(reverse("world:settlement_export", args=[town.pk])).content
    owner_client.post(reverse("world:settlement_import"), {"file": SimpleUploadedFile("s.zip", data)})
    copy = Settlement.objects.filter(owner=module_owner, name=town.name).exclude(pk=town.pk).get()

    def snapshot(settlement):
        return sorted((e.business.business_type.slug, e.name, e.price_cp, e.quantity, e.masterwork)
                      for e in StockEntry.objects.filter(business__settlement=settlement).select_related(
                          "business__business_type"))
    assert snapshot(copy) == snapshot(town)
    assert sorted(copy.businesses.values_list("fortune", flat=True)) == \
        sorted(town.businesses.values_list("fortune", flat=True))

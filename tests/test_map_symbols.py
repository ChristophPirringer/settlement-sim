"""The town map's symbols and markers (rules/map_symbols.py, world/map_symbols.py)."""
import importlib
import json
import math
import re
from pathlib import Path

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from rules.map_symbols import SYMBOLS
from rules.models import BusinessType, DistrictType
from world.generation import generate_people
from world.map_symbols import business_symbols
from world.models import MARKERS_MOST, Business, MapMarker
from world.townmap import SEAT_NAMES, ensure_homes, ensure_map
from world.transfer import import_settlement, read_upload, settlement_zip

pytestmark = pytest.mark.django_db
DATA = Path("rules/data/srd")


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Symbolton", 1500, 11)


@pytest.fixture(scope="module")
def city(make_town):
    return make_town("Blockburg", 10400, 3)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def url(name, town, *args):
    return reverse(f"world:{name}", args=[town.pk, *args])


def symbols_of(town):
    data = ensure_map(town)
    return data, business_symbols(town, data, ensure_homes(town, data))


# The set and the rules ---------------------------------------------------------------

def test_every_symbol_is_one_path_and_every_rule_names_a_symbol(srd_loaded):
    for key, (name, path) in SYMBOLS.items():
        assert str(name) and re.fullmatch(r"M[\d\sMLHVCSQAZmlhvcsqaz.,-]+[Zz]", path), key
    for filename in ("businesses.json", "district_types.json"):
        rows = json.loads((DATA / filename).read_text(encoding="utf-8"))
        chosen = {row["symbol"] for row in rows if "symbol" in row}
        assert chosen and chosen <= set(SYMBOLS)
    # A map handed to the players must not give these away.
    assert not BusinessType.objects.filter(trade_group="crime").exclude(symbol="").exists()


def test_the_migration_gives_existing_rules_their_symbol_but_keeps_edits(srd_loaded):
    migration = importlib.import_module("rules.migrations.0039_map_symbols")
    BusinessType.objects.filter(slug="inns").update(symbol="")
    BusinessType.objects.filter(slug="mills").update(symbol="star")
    migration.standard_symbols(apps, None)
    assert BusinessType.objects.get(slug="inns").symbol == "bed"
    assert BusinessType.objects.get(slug="mills").symbol == "star"


def test_the_editor_offers_the_symbols(client, django_user_model, srd_loaded):
    client.force_login(django_user_model.objects.create_superuser(username="root", password="a-long-test-password-1"))
    inns = BusinessType.objects.get(slug="inns")
    page = client.get(reverse("rules:editor_edit", args=["businesses", inns.pk])).content.decode()
    assert re.search(r'name="symbol" value="bed" checked', page)
    assert page.count('name="symbol"') == len(SYMBOLS) + 1  # and "none"
    assert "Inns and lodging" in client.get(reverse("rules:business_detail", args=["inns"])).content.decode()
    docks = DistrictType.objects.get(slug="docks")
    assert 'value="anchor" checked' in client.get(
        reverse("rules:editor_edit", args=["district-types", docks.pk])).content.decode()


# On the map --------------------------------------------------------------------------

def test_symbols_stand_on_their_buildings(town):
    data, symbols = symbols_of(town)
    homes = ensure_homes(town, data)
    assert symbols["lots"] and symbols["points"]
    kinds = dict(Business.objects.filter(settlement=town).values_list("pk", "business_type__symbol"))
    for _x, _y, kind, lot, seat in symbols["points"]:
        assert kinds[homes[lot]["b"]] == symbols["kinds"][kind]["key"]
        assert seat == int(data["lots"][lot].get("seat") in SEAT_NAMES)


def test_a_city_in_blocks_shows_its_businesses_in_their_districts(city):
    data, symbols = symbols_of(city)
    assert not symbols["lots"] and not data.get("lots")
    wanted = Business.objects.filter(settlement=city).exclude(business_type__symbol="")
    assert len(symbols["points"]) == wanted.count()
    assert all(math.hypot(x, y) < data["radius"] for x, y, *_rest in symbols["points"])
    # The same city gives the same spots.
    assert symbols == symbols_of(city)[1]


def test_the_legend_has_one_line_per_symbol_however_many_there_are(owner_client, city):
    _data, symbols = symbols_of(city)
    assert len(symbols["kinds"]) <= len(SYMBOLS) < len(symbols["points"]) / 5
    assert sum(kind["count"] for kind in symbols["kinds"]) == len(symbols["points"])
    page = owner_client.get(url("town_map", city)).content.decode()
    assert page.count("data-kind=") == len(symbols["kinds"])


def test_a_changed_symbol_shows_at_once(owner_client, town):
    BusinessType.objects.filter(slug="inns").update(symbol="flag")
    DistrictType.objects.filter(slug="market").update(symbol="star")
    page = owner_client.get(url("town_map", town))
    assert "flag" in [kind["key"] for kind in page.context["symbols"]["kinds"]]
    assert "#icon-star" in page.content.decode()


def test_a_click_on_a_business_in_a_city(owner_client, member_client, city, module_owner):
    owner_client.force_login(module_owner)
    ref = symbols_of(city)[1]["points"][0][3]
    info = owner_client.get(url("map_business", city, ref)).json()
    assert info["business"]["name"] and info["mark"]["kind"] == "business" and info["district"]
    assert owner_client.get(url("map_business", city, 0)).status_code == 404


# Markers -----------------------------------------------------------------------------

MARKER = {"name": "Thieves' hideout", "symbol": "skull", "text": "Knock\r\ntwice", "x": "1.5", "y": "-2.25"}


def test_a_marker_is_placed_changed_moved_and_deleted(owner_client, town):
    ensure_map(town)
    saved = owner_client.post(url("marker_save", town), MARKER).json()
    assert saved["text"] == "Knock\ntwice" and (saved["x"], saved["y"]) == (1.5, -2.25) and not saved["stale"]
    page = owner_client.get(url("town_map", town))
    assert page.context["markers"] == [saved]
    changed = owner_client.post(url("marker_save", town), {**MARKER, "id": saved["id"], "name": "Inn", "x": "3"}).json()
    assert (changed["id"], changed["name"], changed["x"]) == (saved["id"], "Inn", 3)
    owner_client.post(url("marker_delete", town, saved["id"]))
    assert not MapMarker.objects.exists()


@pytest.mark.parametrize("wrong", [
    {"name": ""}, {"symbol": "dragon"}, {"symbol": ""}, {"x": "99999"}, {"x": "nan"}, {"y": "inf"}, {"x": ""},
    {"name": "n" * 101}])
def test_a_wrong_marker_is_refused_with_a_reason(owner_client, town, wrong):
    response = owner_client.post(url("marker_save", town), {**MARKER, **wrong})
    assert response.status_code == 400 and response.json()["error"]
    assert not MapMarker.objects.exists()


def test_markers_are_the_owners_alone(member_client, town):
    ensure_map(town)
    marker = MapMarker.objects.create(settlement=town, name="Mine", x=0, y=0)
    assert member_client.post(url("marker_save", town), {**MARKER, "id": marker.pk}).status_code == 404
    assert member_client.post(url("marker_delete", town, marker.pk)).status_code == 404
    assert MapMarker.objects.get().name == "Mine"


def test_a_marker_of_another_settlement_cannot_be_changed(owner_client, town, city):
    marker = MapMarker.objects.create(settlement=city, name="There", x=0, y=0)
    assert owner_client.post(url("marker_save", town), {**MARKER, "id": marker.pk}).status_code == 404
    assert owner_client.post(url("marker_save", town), {**MARKER, "id": "²"}).status_code == 404


def test_a_map_takes_only_so_many_markers(owner_client, town):
    MapMarker.objects.bulk_create([MapMarker(settlement=town, name="m", x=0, y=0) for _ in range(MARKERS_MOST)])
    assert owner_client.post(url("marker_save", town), MARKER).status_code == 400


def test_markers_stay_when_the_map_is_redrawn_and_say_so(owner_client, town):
    ensure_map(town)
    saved = owner_client.post(url("marker_save", town), MARKER).json()
    before = town.__class__.objects.get(pk=town.pk).map_data["town_radius"]
    town.population = 3000
    town.save()
    generate_people(town)
    page = owner_client.get(url("town_map", town))
    after = town.__class__.objects.get(pk=town.pk).map_data["town_radius"]
    marker = page.context["markers"][0]
    assert marker["id"] == saved["id"] and marker["stale"]
    assert marker["x"] == pytest.approx(1.5 * after / before)
    moved = owner_client.post(url("marker_save", town), {**MARKER, "id": saved["id"], "x": "2"}).json()
    assert not moved["stale"]


def test_markers_travel_with_the_settlement_zip(town, module_owner):
    ensure_map(town)
    MapMarker.objects.create(settlement=town, name="Hideout", symbol="skull", text="a\nb", x=1.5, y=-2,
                             map_fingerprint=town.map_fingerprint)
    content = read_upload(SimpleUploadedFile("town.zip", settlement_zip(town)))
    content["markers"] += [{**content["markers"][0], "x": "nan"}, {**content["markers"][0], "x": None},
                           {**content["markers"][0], "name": "Odd", "symbol": "dragon"}]
    copy, _report = import_settlement(module_owner, content)
    rows = list(copy.map_markers.values_list("name", "symbol", "text", "x", "y"))
    assert rows == [("Hideout", "skull", "a\nb", 1.5, -2.0), ("Odd", "pin", "a\nb", 1.5, -2.0)]

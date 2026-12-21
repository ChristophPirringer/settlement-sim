"""The buildings of the peoples (engine/race_buildings.py, engine/bouts.py):
stages, goods, spells for hire, bouts, the map and the rules editor."""
import json
import random
from collections import Counter

import pytest
from django.urls import reverse

from engine.bouts import day_card, validate_bout, winning_chance
from engine.race_buildings import ensure_quarter, stage_at, validate_stages
from engine.stock import SIZE_ORDER, stock_for, validate_stock
from rules.models import BusinessType, Race
from world.map_symbols import business_symbols
from world.previews import business_rows
from world.race_buildings import bouts_of_day, stage_of
from world.townmap import ensure_homes, ensure_map, seat_numbers

pytestmark = pytest.mark.django_db

STAGES = [{"from": "Thorp", "name": "Hut", "description": "A hut."},
          {"from": "Large town", "name": "Hall", "description": "A hall."},
          {"from": "Large city", "name": "Wharf", "description": "A wharf.", "not_with": ["no-airships"]}]


# Engine --------------------------------------------------------------------------

def test_the_stage_follows_the_size_and_the_conditions():
    names = [stage_at(STAGES, size)[1]["name"] for size in SIZE_ORDER]
    assert names == ["Hut"] * 4 + ["Hall"] * 2 + ["Wharf"] * 2
    assert stage_at(STAGES, "Metropolis", {"no-airships"}) == (2, STAGES[1])
    assert stage_at(STAGES[1:], "Village") == (0, None)


@pytest.mark.parametrize("change", [
    {"from": "Megacity"}, {"name": ""}, {"description": None}, {"staff": [3, 1]}, {"staff": [True, 2]},
    {"map": "tiny"}, {"not_with": ["no-such-tag"]}, {"patterns": ["{nonsense}"]}, {"colour": "red"}])
def test_malformed_stages_are_refused(change):
    from engine.parameters import TAGS

    validate_stages(STAGES, TAGS)
    with pytest.raises(ValueError):
        validate_stages([{**STAGES[0], **change}], TAGS)
    with pytest.raises(ValueError):
        validate_stages([STAGES[1], STAGES[0]], TAGS)  # from large to small


def test_a_race_with_a_quarter_has_its_building_there():
    placed, districts = [{"forge": 1, "inns": 2}, {"inns": 1}], [{"race": None}, {"race": "dwarf"}]
    ensure_quarter(placed, districts, {"forge": "dwarf"})
    assert placed == [{"inns": 2}, {"forge": 1, "inns": 1}]
    ensure_quarter(placed, districts, {"forge": "elf"})  # no quarter: it stays
    assert placed[1]["forge"] == 1


CASTERS = [{"name": "Druid", "list": "druid", "level": 7, "top": 4}, {"name": "Cleric", "list": "cleric", "level": 5, "top": 3}]
SPELLS = {"cure": {"name": "Cure", "levels": {"cleric": 1, "druid": 1}}, "mend": {"name": "Mend", "levels": {"druid": 0}},
          "heal": {"name": "Heal", "levels": {"cleric": 6}}, "fly": {"name": "Fly", "levels": {"wizard": 3}}}


def _stock(entries, **options):
    return stock_for(random.Random(1), entries, {"axe": {"name": "Axe", "category": "weapon", "group": "", "cost_cp": 1000},
                                                 "rope": {"name": "Rope", "category": "gear", "group": "", "cost_cp": 100}},
                     "Small city", 50, 50, 0, **options)


def test_only_spells_someone_here_can_cast_are_sold_at_the_srd_price():
    entries = [{"spells": ["cure", "mend", "heal", "fly", "gone"], "count": [9, 9]}]
    rows = {row["name"]: row for row in _stock(entries, casters=CASTERS, spells=SPELLS)}
    assert set(rows) == {"Spell: Cure", "Spell: Mend"}
    assert rows["Spell: Cure"]["price_cp"] == pytest.approx(5 * 1 * 1000, rel=0.1)  # the cleric: the lowest level that can
    assert "a cleric of caster level 5" in rows["Spell: Cure"]["description"]
    assert rows["Spell: Mend"]["price_cp"] == pytest.approx(7 * 500, rel=0.1)
    assert _stock(entries, spells=SPELLS) == []


def test_later_stages_sell_more_and_a_quality_has_its_own_name_and_price():
    made = {"name": "Clan-forged {item}", "description": "Hard.", "price_cp": {"weapon": 60000}}
    entries = [{"items": ["axe", "rope"], "count": [2, 2], "stage": 2, "quality": made},
               {"name": "Nails", "tier": "rich", "kind": "goods", "price_cp": 5, "always": True}]
    assert [row["name"] for row in _stock(entries, stage=1)] == ["Nails"]
    rows = {row["name"]: row for row in _stock(entries, stage=2)}
    assert set(rows) == {"Nails", "Clan-forged axe"}  # rope is no weapon
    assert rows["Clan-forged axe"]["price_cp"] == pytest.approx(61000, rel=0.1)
    assert rows["Clan-forged axe"]["item"] == "axe"


@pytest.mark.parametrize("entry", [
    {"items": ["axe"], "count": [1, 1], "stage": -1}, {"spells": [], "count": [1, 1]}, {"spells": ["cure"]},
    {"items": ["axe"], "count": [1, 1], "quality": {"name": "Better", "price_cp": {"weapon": 1}}},
    {"items": ["axe"], "count": [1, 1], "quality": {"name": "{item} {0}", "price_cp": {"weapon": 1}}},
    {"items": ["axe"], "count": [1, 1], "quality": {"name": "Fine {item}", "price_cp": {"weapon": -1}}},
    {"name": "Fight", "tier": "poor", "kind": "goods", "price_cp": 1, "bout": {"fighters": "any", "sides": [1, 1], "prize_cp": 1}},
    {"name": "Fight", "tier": "poor", "kind": "event", "price_cp": 1, "bout": {"fighters": "any", "sides": [1, 99], "prize_cp": 1}}])
def test_malformed_stock_is_refused(entry):
    with pytest.raises(ValueError):
        validate_stock([entry])


def _people(n=30):
    return [{"key": k, "level": 1 + k % 6, "ability": 10 + k % 8, "magic": k % 5 == 0} for k in range(n)]


OFFERS = [{"name": "Plain", "bout": {"fighters": "martial", "sides": [1, 1], "prize_cp": 100}},
          {"name": "Two", "bout": {"fighters": "martial", "sides": [1, 2], "prize_cp": 500}},
          {"name": "Magic", "bout": {"fighters": "magic", "sides": [1, 1], "prize_cp": 900}},
          {"name": "Beast", "bout": {"fighters": "any", "sides": [1, 1], "prize_cp": 300,
                                     "beasts": [{"name": "wolf", "level": 1}, {"name": "bear", "level": 5}]}}]


def test_a_day_of_bouts():
    wins = total = 0
    for day in range(200):
        card = day_card(random.Random(day), OFFERS, _people(), 4)
        assert len(card) == 4
        fighting = [f["key"] for bout in card for side in bout["sides"] for f in side if "key" in f]
        assert len(fighting) == len(set(fighting))  # nobody fights twice a day
        for bout in card:
            sizes = [len(side) for side in bout["sides"]]
            assert sizes == next(o["bout"]["sides"] for o in OFFERS if o["name"] == bout["name"])
            if bout["name"] == "Magic":
                assert all(f["magic"] for side in bout["sides"] for f in side)
            if bout["name"] == "Plain":
                assert not any(f["magic"] for side in bout["sides"] for f in side)
            assert bout["prize_cp"] > 0 and min(bout["odds"]) > 1
            # Backing both sides never wins: the house keeps its cut.
            assert sum(1 / odds for odds in bout["odds"]) > 1
            favourite = min((0, 1), key=lambda n: bout["odds"][n])
            wins += bout["winner"] == favourite
            total += 1
    assert 0.5 < wins / total < 0.9


def test_bouts_without_enough_fighters_are_not_held():
    assert day_card(random.Random(1), OFFERS[:3], [], 5) == []
    assert day_card(random.Random(1), [], _people(), 5) == []
    assert winning_chance([3], [3]) == 0.5 and winning_chance([5], [1]) > 0.9
    with pytest.raises(ValueError):
        validate_bout({"fighters": "cooks", "sides": [1, 1], "prize_cp": 1})


# Rules data ------------------------------------------------------------------------

def test_every_core_race_has_a_building_with_three_stages():
    types = {t.race.slug: t for t in BusinessType.objects.exclude(race=None).select_related("race")}
    assert set(types) == set(Race.objects.values_list("slug", flat=True))
    for business_type in types.values():
        business_type.full_clean()
        assert len(business_type.stages) == 3 and business_type.stages[0]["from"] == "Thorp"
        assert business_type.symbol and business_type.owner_profession
        assert {entry.get("stage", 1) for entry in business_type.stock} == {1, 2, 3}, business_type
    assert len({t.symbol for t in types.values()}) == len(types)


# Towns ------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Twofolk", 6000, 5, races=("elf", "half-orc"), tags=("forest",))


def test_only_the_dominant_races_have_one_each(town):
    found = town.businesses.exclude(business_type__race=None).select_related("business_type__race", "owner__race")
    assert Counter(b.business_type.race.slug for b in found) == {"elf": 1, "half-orc": 1}
    for business in found:
        race = business.business_type.race
        assert business.owner.race == race and {p.race_id for p in business.staff.all()} == {race.pk}
        stage = stage_of(business)
        assert stage["number"] == 2 and stage["next"]["from"] == "Large city"
        low, high = business.business_type.stages[1]["staff"]
        assert low <= business.staff.count() <= high + 6  # and guards


def test_a_village_has_the_first_stage_and_a_city_the_last(town):
    rows = {}
    for population in (60, 6000, 13000):
        town.population = population
        rows[population] = [r["count"] for r in business_rows(town)[0] if r["slug"] == "elven-groves"]
    assert rows == {60: [1], 6000: [1], 13000: [1]}
    building = town.businesses.select_related("business_type").get(business_type__slug="elven-groves")
    building.settlement = town
    assert stage_of(building)["name"] == "Great grove"


def test_no_airships_where_there_are_none(town):
    town.population, town.tags = 13000, []
    wharf = town.businesses.first()
    wharf.settlement, wharf.business_type = town, BusinessType.objects.get(slug="gnomish-workshops")
    assert stage_of(wharf)["name"] == "Airship wharf"
    town.tags = ["no-airships"]
    assert stage_of(wharf)["name"] == "Crafts hall" and stage_of(wharf)["next"] is None


def test_the_spells_of_the_grove_come_from_elves_who_live_there(town):
    spells = town.businesses.get(business_type__slug="elven-groves").stock.filter(name__startswith="Spell:")
    assert spells.exists() and all(row.price_cp >= 400 for row in spells)
    casters = town.people.filter(race__slug="elf", character_class__spellcasting__style__in=["prepared", "spellbook"])
    assert casters.exists()


def test_the_day_of_the_fighting_pit(town, client, module_owner):
    pit = town.businesses.select_related("business_type", "settlement").get(business_type__slug="half-orc-fighting-pits")
    card = bouts_of_day(pit, 3)
    assert card and card == bouts_of_day(pit, 3) and card != bouts_of_day(pit, 4)
    client.force_login(module_owner)
    url = reverse("world:business_detail", args=[town.pk, pit.pk])
    for day in ("", "3", "abc", "-1", "\u00b2", "9" * 30, "<script>"):
        page = client.get(url, {"day": day})
        assert page.status_code == 200 and "Today&#x27;s bouts" in page.content.decode().replace("Today's", "Today&#x27;s")
        assert "<script>\"" not in page.content.decode()
    other = town.businesses.filter(business_type__slug="inns").select_related("business_type", "settlement").first()
    assert bouts_of_day(other, 0) == [] and stage_of(other) is None


def test_they_stand_on_a_block_of_their_own_and_in_the_legend(town, client, module_owner):
    data = ensure_map(town)
    homes = ensure_homes(town, data)
    lots = {lot["seat"]: i for i, lot in enumerate(data["lots"]) if lot.get("seat") in ("elven-groves", "half-orc-fighting-pits")}
    assert len(lots) == 2 and not set(lots.values()) & set(seat_numbers(data))  # not a seat of power
    grove = town.businesses.get(business_type__slug="elven-groves")
    assert homes[lots["elven-groves"]]["b"] == grove.pk
    symbols = business_symbols(town, data, homes)
    peoples = [kind for kind in symbols["kinds"] if kind["race"]]
    assert {kind["label"] for kind in peoples} == {"Sacred grove", "Fighting hall"}
    assert symbols["kinds"][:2] == peoples  # first in the list
    client.force_login(module_owner)
    page = client.get(reverse("world:town_map", args=[town.pk])).content.decode()
    assert page.count("data-people=") == 2 and "Sacred grove</a>" in page
    info = client.get(reverse("world:map_building", args=[town.pk, lots["elven-groves"]])).json()
    assert info["seat"] is None and info["description"].startswith("A small park of old trees")


def test_the_map_shows_them_before_the_people_are_made(make_town, client, module_owner):
    empty = make_town("Unpeopled", 6000, 5, races=("dwarf",), generate=False)
    data = ensure_map(empty)
    (kind,) = [kind for kind in business_symbols(empty, data, {})["kinds"]]
    assert kind["label"] == "Clan forge" and kind["race"] == "Dwarf"
    client.force_login(module_owner)
    assert client.get(reverse("world:town_map", args=[empty.pk])).status_code == 200
    lot = next(i for i, lot in enumerate(data["lots"]) if lot.get("seat") == "dwarven-forges")
    assert "clans work here" in client.get(reverse("world:map_building", args=[empty.pk, lot])).json()["description"]


# A new race in the editor --------------------------------------------------------------

@pytest.fixture
def editor(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("chief", password="x"))
    return client


def _form(client, **changes):
    page = client.get(reverse("rules:editor_add", args=["businesses"]))
    data = {}
    for name, field in page.context["form"].fields.items():
        value = page.context["form"].get_initial_for_field(field, name)
        data[name] = json.dumps(value) if isinstance(value, (list, dict)) else "" if value is None else value
    data = {k: v for k, v in data.items() if v is not False}
    rules = page.context["rules"]
    data.update({f"{rules.prefix}-TOTAL_FORMS": 0, f"{rules.prefix}-INITIAL_FORMS": 0})
    return {**data, **changes}


def test_a_new_race_gets_its_building_in_the_editor(editor, make_town):
    from rules.models import Profession, Source
    from world.generation import generate_people
    from world.models import Settlement

    kobold = Race.objects.get(slug="gnome")
    kobold.pk, kobold.slug, kobold.name = None, "kobold", "Kobold"
    kobold.save()
    stages = [{"from": "Thorp", "name": "Trap yard", "description": "They build traps here.", "staff": [2, 2]}]
    stock = [{"name": "Snare", "tier": "poor", "kind": "goods", "price_cp": 100, "always": True}]
    good = _form(editor, name="Kobold Yards", slug="kobold-yards", description="Traps.", support_value=1000, race=kobold.pk,
                 stages=json.dumps(stages), stock=json.dumps(stock), source=Source.objects.first().pk, is_active="on",
                 staff="[1, 2]", symbol="gear", naming="{}", guards="{}", owner_profession=Profession.objects.get(slug="engineer").pk,
                 professions=[Profession.objects.get(slug="engineer").pk])
    add = reverse("rules:editor_add", args=["businesses"])
    # Refused: a race without stages, stages without a race, an unknown spell.
    for bad in ({"stages": "[]"}, {"race": ""}, {"stock": json.dumps([{"spells": ["no-such-spell"], "count": [1, 1]}])},
                {"stages": json.dumps([{**stages[0], "from": "Moon"}])}):
        page = editor.post(add, {**good, **bad})
        assert page.status_code == 200 and page.context["form"].errors, bad
    assert not BusinessType.objects.filter(slug="kobold-yards").exists()
    page = editor.post(add, good)
    assert page.status_code == 302, page.context["form"].errors
    town = Settlement.objects.create(owner_id=editor.session["_auth_user_id"], name="Den", population=300, seed=4)
    town.dominant_races.set([kobold])
    generate_people(town)
    yard = town.businesses.get(business_type__slug="kobold-yards")
    assert stage_of(yard)["name"] == "Trap yard" and yard.stock.get().name == "Snare"
    assert yard.owner.race == kobold
    assert "Kobold Yards" in editor.get(reverse("rules:race_detail", args=["kobold"])).content.decode()
    assert "Trap yard" in editor.get(reverse("rules:business_detail", args=["kobold-yards"])).content.decode()


def test_the_editor_is_for_the_superadmin(client, module_owner):
    client.force_login(module_owner)
    assert client.post(reverse("rules:editor_add", args=["businesses"]), {"name": "Mine"}).status_code in (302, 403, 404)
    assert not BusinessType.objects.filter(name="Mine").exists()


def test_a_race_with_a_building_is_not_deleted_from_under_it(editor):
    gnome = Race.objects.get(slug="gnome")
    gnome.pk, gnome.slug, gnome.name = None, "kobold", "Kobold"  # one no settlement uses
    gnome.save()
    BusinessType.objects.filter(slug="gnomish-workshops").update(race=gnome)
    url = reverse("rules:editor_delete", args=["races", gnome.pk])
    assert editor.get(url).status_code == 200
    assert editor.post(url).status_code == 302
    assert Race.objects.filter(slug="kobold").exists()
    BusinessType.objects.filter(slug="gnomish-workshops").delete()
    assert editor.post(url).status_code == 302
    assert not Race.objects.filter(slug="kobold").exists()

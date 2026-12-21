"""Diseases and outbreaks (engine/plague.py, world/outbreaks.py,
world/outbreak_views.py)."""
import json

import pytest
from django.urls import reverse

from engine.plague import (
    ABILITIES, BUSIEST, CHILD, MEASURES, SERVED, SPREAD, circles, daily_counts, parse_damage, parse_dice, serving, simulate,
    simulate_districts, state_on, usual_measures,
)
from rules.models import Disease
from rules.reset import reset_to_standard
from world.generation import generate_people
from world.models import Business, MaritalStatus, Office, Outbreak, OwnDisease, Person, Presence, Settlement, Vacancy
from world.outbreaks import (
    apply_day, clean_settings, food_places, gather, next_number, on_day, outcome, relief, search_starts, set_start, some_start, start_target,
    status_note, suggested_measures, totals, undo,
)

# --- The engine -------------------------------------------------------------------------

DISEASE = {"infection": "contact", "dc": 14, "incubation": "1d3", "damage": "1d4 Con", "saves_to_recover": 2,
           "magical": False, "contagious_early": False}


def crowd(count=400, **changes):
    """People in households of four and districts of a hundred."""
    return {i: {"fort": 0, "immune": None, **{a: 10 for a in ABILITIES}, "household": i // 4, "family": [(i + 50) % count],
                "work": i % 20, "visits": [i % 5], "district": i // 100, "healer": False, "magic": 0, **changes}
            for i in range(count)}


def settings(infection="contact", measures=None, **changes):
    return {**clean_settings({"infection": infection, "days": 365, "weak_die": 0, "measures": measures or {}}), **changes}


def run(people=None, disease=None, start=None, seed=1, **changes):
    people = people or crowd()
    return simulate(seed, people, {**DISEASE, **(disease or {})}, settings(**changes),
                    start or {"place": "x", "pool": sorted(people)})


def test_dice_and_damage_are_read():
    assert parse_dice("1d4") == (1, 4, 0) and parse_dice("2D6 + 1") == (2, 6, 1) and parse_dice("3") == (0, 0, 3)
    assert parse_damage("1d3 Dex, 1d3 Constitution") == [("dex", (1, 3, 0)), ("con", (1, 3, 0))]
    assert parse_damage("") == []
    for wrong in ("d6", "1d0", "x", "", "1d6d6"):
        with pytest.raises(ValueError):
            parse_dice(wrong)
    with pytest.raises(ValueError):
        parse_damage("1d4 Luck")


def test_the_same_seed_gives_the_same_outbreak():
    assert run() == run() and run() != run(seed=2)


def test_the_course_of_the_illness_follows_the_days():
    found = run()
    assert len(found["events"]) > 50
    assert len({event[0] for event in found["events"]}) == len(found["events"])
    known = set()
    for index, caught, source, circle, ill, down, end, fate in found["events"]:
        assert caught < ill <= caught + 3 and (end is None) == (fate is None)
        assert end is None or end >= ill
        assert down is None or down >= ill
        assert (source is None) == (circle == "start") and (source is None or source in known)
        known.add(index)
        assert fate != "recovered" or end >= ill + 2  # two saves in a row take two days
    assert {event[7] for event in found["events"]} == {"recovered", "dead"}


def test_only_constitution_kills_unless_the_weak_die():
    without = run(disease={"damage": "1d4 Str"})
    assert "dead" not in {event[7] for event in without["events"]}
    assert any(event[5] is not None for event in without["events"])
    assert "dead" in {event[7] for event in run(disease={"damage": "1d4 Str"}, weak_die=20)["events"]}


def test_strong_people_and_immune_ones():
    assert len(run(crowd(fort=12))["events"]) < len(run()["events"]) / 4
    assert not run(crowd(immune="disease"))["events"]
    assert run(crowd(immune="disease"), disease={"magical": True})["events"]
    assert not run(crowd(immune="all"), disease={"magical": True})["events"]
    # Whoever it starts with is ill whatever they are.
    assert len(run(crowd(immune="all"), start={"person": 5})["events"]) == 1


def test_a_disease_only_magic_cures():
    endless = run(disease={"saves_to_recover": 0})
    assert "recovered" not in {event[7] for event in endless["events"]}
    people = crowd()
    people[0].update(magic=50, immune="all")
    healed = run(people, disease={"saves_to_recover": 0}, measures={"magic": 5})
    assert "recovered" in {event[7] for event in healed["events"]}


def market(count=400, staff=2, **changes):
    """Everyone works alone but the staff of one place, which all visit."""
    people = crowd(count, **changes)
    for i, person in people.items():
        person.update(work="shop" if i < staff else f"alone {i}", visits=["shop"], household=i, family=[], district=None)
    return people


ONLY_THERE = {"spread": {**dict.fromkeys(SPREAD["contact"], 0), "visits": 0.2}}


def test_staff_meet_many_more_people_than_their_customers():
    people = market()
    pools = circles(people)
    assert serving(people, pools) == {"shop": BUSIEST}  # not the 60 of the bare numbers
    few = market(20)
    assert serving(few, circles(few))["shop"] == pytest.approx(SERVED * 20 / 2)

    def caught(start, **changes):
        return sum(event[2] == start for seed in range(20)
                   for event in run(people, start={"person": start}, seed=seed, **ONLY_THERE, **changes)["events"])
    assert caught(0) > 3 * caught(300) > 0
    assert caught(0, measures={"close_visits": 0}) == 0


def test_customers_infect_the_staff():
    people = market()
    first = [run(people, start={"person": 300}, seed=seed, **ONLY_THERE)["events"][1:2] for seed in range(60)]
    first = [events[0] for events in first if events]
    staff = sum(event[0] < 2 for event in first)
    assert staff > len(first) / 10  # two of 400 people: 0.5% if they were met like anyone else
    assert {event[3] for event in first} == {"visits"}


def test_food_carries_only_what_is_eaten():
    people = market()

    def caught(infection, food):
        return [simulate(seed, people, {**DISEASE, "infection": infection}, settings(**ONLY_THERE), {"person": 0},
                         food)["events"] for seed in range(12)]
    assert sum(map(len, caught("ingested", {"shop"}))) > sum(map(len, caught("ingested", frozenset())))
    assert caught("inhaled", {"shop"}) == caught("inhaled", frozenset())


@pytest.mark.parametrize("measure", ["sick_home", "close_visits", "close_districts", "care", "magic"])
def test_every_measure_helps(measure):
    people = crowd(800)
    for i in range(0, 800, 40):
        people[i].update(healer=True, magic=1)

    def sum_of(measures):
        rows = [run(people, seed=seed, measures=measures)["events"] for seed in range(6)]
        return sum(len(events) for events in rows) + 2 * sum(event[7] == "dead" for events in rows for event in events)
    assert sum_of({measure: 0}) < sum_of({})


def test_fewer_helpers_help_less():
    people = crowd(800)
    for i in range(0, 800, 20):
        people[i].update(healer=True, magic=1, immune="all")

    def caught(measure, **changes):
        return [run(people, seed=seed, measures={measure: 0}, **changes)["events"] for seed in range(6)]
    for measure, setting in (("care", "healers"), ("magic", "casters")):
        assert caught(measure, **{setting: None}) == caught(measure, **{setting: 40})  # all there are
        assert caught(measure, **{setting: 0}) == [run(people, seed=seed)["events"] for seed in range(6)]
        assert (sum(map(len, caught(measure))) < sum(map(len, caught(measure, **{setting: 3})))
                <= 1.1 * sum(map(len, caught(measure, **{setting: 0}))))


def test_nobody_leaves_a_closed_district():
    people = crowd()
    found = run(people, start={"person": 5}, measures={"close_districts": 0}, seed=3)
    assert {people[event[0]]["district"] for event in found["events"]} == {0}


def test_counts_agree_with_the_states():
    people, found = crowd(), run()
    rows = daily_counts(found["events"], found["days"], {i: p["district"] for i, p in people.items()})
    for day in (0, 3, 10, found["days"]):
        for number, days in rows.items():
            mine = [state_on(event, day) for event in found["events"] if people[event[0]]["district"] == number]
            assert days[day] == [mine.count(s) for s in ("incubating", "ill", "helpless", "recovered", "dead")]


def test_children_are_caught_too():
    people = crowd()
    people[7] = {**people[7], **CHILD}
    assert any(event[0] == 7 for seed in range(5) for event in run(people, seed=seed)["events"])


def test_a_city_without_people_goes_by_districts():
    sizes = {n: 5000 for n in range(1, 41)}
    found = simulate_districts(1, sizes, DISEASE, settings(), 3)
    assert found == simulate_districts(1, sizes, DISEASE, settings(), 3)
    last = {n: sum(rows[-1]) for n, rows in found["districts"].items()}
    assert 0 < sum(last.values()) <= 200000 and all(0 <= n <= 5002 for n in last.values())
    early = {n: sum(rows[8]) for n, rows in found["districts"].items()}
    assert max(early, key=early.get) == 3
    helped = simulate_districts(1, sizes, DISEASE, settings(measures={m: 10 for m in MEASURES}), 3)
    assert sum(sum(rows[-1]) for rows in helped["districts"].values()) < sum(last.values())


def test_settings_stay_within_their_limits():
    kept = clean_settings({"infection": "x", "days": "9999", "weak_die": "-3", "source_people": "nan?",
                           "spread": {"household": "500", "town": "1,5"}, "measures": {"care": "7", "magic": "", "x": 1}})
    assert kept["days"] == 365 and kept["weak_die"] == 0 and kept["source_people"] == 5
    assert kept["spread"] == {**SPREAD["contact"], "household": 100, "town": 1.5}
    assert kept["measures"] == {**dict.fromkeys(MEASURES), "care": 7}


def test_the_usual_measures_fit_the_town():
    middle = dict.fromkeys(("development", "militarization", "religiosity", "magic", "trade_access"), 50)

    def usual(tags=(), districts=3, healers=True, casters=True, **changes):
        return usual_measures({**middle, **changes}, tags, districts, healers, casters)
    plain = usual()
    assert set(plain) == set(MEASURES) and plain["close_districts"] is None
    assert plain["care"] < plain["magic"] < plain["close_visits"] and plain["sick_home"] < plain["close_visits"]
    assert usual(healers=False)["care"] is None and usual(casters=False)["magic"] is None
    assert usual(militarization=90)["close_districts"] and usual(militarization=90, districts=0)["close_districts"] is None
    lawless = usual(militarization=10, development=10)
    assert lawless["close_visits"] is None and lawless["sick_home"] > plain["sick_home"]
    assert usual(trade_access=100)["close_visits"] > plain["close_visits"] > usual(tags=["plague"])["close_visits"]
    for value in (0, 100):
        assert all(day is None or 1 <= day <= 60 for day in usual(**dict.fromkeys(middle, value)).values())


# --- In a settlement ----------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Plagueham", 2500, 31)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def url(name, town, *args):
    return reverse(f"world:{name}", args=[town.pk, *args])


def outbreak(town, slug="slimy-doom", start=None, seed=1, **changes):
    disease = Disease.objects.get(slug=slug)
    row = Outbreak(settlement=town, number=next_number(town), name="Test", seed=seed, disease={**disease.numbers(), "choice": f"rules:{slug}"},
                   settings={**clean_settings({"infection": disease.infection, "source_people": 20}), **changes})
    kind, key = start or some_start(town, disease.infection, seed)
    set_start(row, kind, key, start_target(town, kind, key))
    row.save()
    return row


def snapshot(town):
    """Everything an outbreak may change."""
    return (list(Person.records.filter(settlement=town).order_by("index").values(
                "index", "presence", "died_years_ago", "household", "district", "workplace", "marital_status", "partner")),
            list(town.offices.order_by("pk").values("pk", "holder", "vacancy", "predecessor")),
            list(town.businesses.order_by("pk").values("pk", "owner")),
            list(town.districts.values("number", "adults", "businesses")))


@pytest.mark.django_db
def test_the_srd_diseases_are_there():
    rows = {d.slug: d for d in Disease.objects.all()}
    assert len(rows) == 10
    assert (rows["cackle-fever"].infection, rows["cackle-fever"].dc, rows["cackle-fever"].damage) == ("inhaled", 16, "1d6 Wis")
    assert rows["devil-chills"].saves_to_recover == 3 and rows["mummy-rot"].saves_to_recover == 0
    for disease in rows.values():
        disease.full_clean()
    Disease.objects.filter(slug="shakes").update(dc=99)
    reset_to_standard()
    assert Disease.objects.get(slug="shakes").dc == 13


@pytest.mark.django_db
def test_the_people_are_gathered_with_their_rules(town):
    paladin = town.people.order_by("index").first()
    Person.records.filter(pk=paladin.pk).update(
        class_levels=[{"class": "paladin", "levels": 6}], con_score=14, cha_score=16)
    people, district_of = gather(town)
    assert len(people) == Person.records.filter(settlement=town, presence__in=["resident", "child"]).count()
    row = people[paladin.index]
    assert row["immune"] == "all" and row["fort"] >= 5 + 3 and 0 < row["magic"] < 1
    children = set(Person.records.filter(settlement=town, presence="child").values_list("index", flat=True))
    assert children and all(people[i]["work"] is None and people[i]["con"] == 8 for i in children)
    assert all(people[i]["household"] is not None for i in children)
    assert all(index not in person["family"] for index, person in people.items())
    assert set(district_of.values()) == set(town.districts.values_list("number", flat=True))


@pytest.mark.django_db
def test_people_visit_a_tavern_a_food_shop_and_their_temple(town):
    people, _districts = gather(town)
    kinds = {b.pk: b.business_type for b in town.businesses.select_related("business_type")}
    food = food_places(town)
    visited = {place for person in people.values() for place in person["visits"]}
    slugs = {kinds[pk].slug for pk in visited}
    assert {"taverns-restaurants", "bakers", "barbers", "shrines"} <= slugs and not slugs & {"bookbinders", "blacksmiths"}
    assert {"taverns-restaurants", "bakers"} <= {kinds[pk].slug for pk in food}
    assert not {"chandlers", "barbers", "shrines"} & {kinds[pk].slug for pk in food}
    for person in people.values():
        assert sum(kinds[pk].customers == "daily" for pk in person["visits"]) == (person["work"] is not None or bool(person["visits"]))
    # Those who work there are found by their customers, and find them.
    assert visited & {person["work"] for person in people.values()}
    starts = {some_start(town, "ingested", seed) for seed in range(30)}
    assert {kind for kind, _key in starts} == {"place", "business"}


@pytest.mark.django_db
def test_working_it_out_changes_nothing(town):
    before = snapshot(town)
    row = outbreak(town)
    found = outcome(row)
    assert found["events"] and snapshot(town) == before
    assert outcome(Outbreak.objects.get(pk=row.pk)) == found
    assert sum(totals(found)[-1]) == len(found["events"])


@pytest.mark.django_db
def test_it_starts_with_a_person_business_place_or_district(town):
    person = town.people.first()
    business = town.businesses.filter(business_type__slug="taverns-restaurants").select_related("business_type").first()
    found = outcome(outbreak(town, start=("person", str(person.number))))
    assert found["events"][0][0] == person.index and found["events"][0][1] == 0
    for start in (("business", f"{business.business_type.slug}#{business.number}"), ("place", "0"), ("district", "1")):
        first = outcome(outbreak(town, start=start))["events"][0]
        assert first[2] is None and first[3] == "start", start
    dead = Person.records.filter(settlement=town, presence=Presence.DECEASED).first()
    assert start_target(town, "person", str(dead.number)) is None
    assert start_target(town, "hook", "1") is None and start_target(town, "person", "x") is None


@pytest.mark.django_db
def test_starts_are_found_by_name_and_number(town):
    person = town.people.first()
    assert [row["key"] for row in search_starts(town, f"#{person.number}")] == [str(person.number)]
    assert person.full_name in [row["label"] for row in search_starts(town, person.full_name)]
    kinds = {row["kind"] for row in search_starts(town, "tavern")}
    assert "business" in kinds
    assert "district" in {row["kind"] for row in search_starts(town, town.districts.first().name)}
    assert search_starts(town, "  ") == []


@pytest.mark.django_db
def test_the_deaths_can_be_made_real_and_undone(town):
    before = snapshot(town)
    row = outbreak(town)
    found = outcome(row)
    day = found["days"]
    dead = {event[0] for event, state in on_day(found, day) if state == "dead"}
    assert len(dead) > 100
    partners = dict(Person.records.filter(settlement=town, index__in=dead, partner__presence="resident").exclude(
        partner__index__in=dead).values_list("partner__index", "marital_status"))
    owned = set(Business.objects.filter(settlement=town, owner__index__in=dead).values_list("pk", flat=True))
    held = set(Office.objects.filter(settlement=town, holder__index__in=dead).values_list("pk", flat=True))
    assert partners and owned and held
    assert apply_day(row, day) == len(dead)

    records = {p.index: p for p in Person.records.filter(settlement=town).select_related("partner")}
    assert all(records[i].presence == Presence.DECEASED and records[i].died_years_ago == 0 and records[i].district_id is None
               for i in dead)
    for index, status in partners.items():
        partner = records[index]
        if status == MaritalStatus.MARRIED:
            assert partner.marital_status == MaritalStatus.WIDOWED and partner.partner.index in dead
        else:
            assert partner.marital_status == MaritalStatus.SINGLE and partner.partner is None
    assert not town.businesses.filter(owner__presence="deceased").exists()
    assert not town.offices.filter(holder__presence="deceased").exists()
    assert set(town.offices.filter(pk__in=held).values_list("vacancy", flat=True)) == {Vacancy.DIED}
    assert sum(town.districts.values_list("adults", flat=True)) == town.people.count()

    assert undo(Outbreak.objects.get(pk=row.pk))
    assert snapshot(town) == before and not undo(Outbreak.objects.get(pk=row.pk))


@pytest.mark.django_db
def test_only_one_outbreak_is_real_at_a_time(town):
    first, second = outbreak(town), outbreak(town, seed=2)
    assert apply_day(first, 0) == 0 and first.applied  # nobody is dead yet, but some are infected
    undo(first)
    nobody = outbreak(town, source_people=0)
    assert apply_day(nobody, 0) == 0 and not nobody.applied
    assert apply_day(first, 365)
    assert apply_day(second, 365) is None
    alive = town.people.count()
    undo(first)
    assert town.people.count() > alive
    assert apply_day(second, 365)


@pytest.mark.django_db
def test_everyone_reached_has_a_note_while_it_is_real(owner_client, town):
    row = outbreak(town)
    found = outcome(row)
    day = max(range(found["days"] + 1), key=lambda d: sum(n > 0 for n in totals(found)[d]))
    reached = {state: event for event, state in on_day(found, day)}
    assert len(reached) >= 4
    people = {p.index: p for p in Person.records.filter(settlement=town)}
    assert status_note(people[found["events"][0][0]]) is None
    apply_day(row, day)
    words = {"incubating": "not ill yet", "ill": "Ill with Slimy doom since day", "helpless": "Bedridden",
             "recovered": "Recovered from Slimy doom on day", "dead": "Died of Slimy doom on day"}
    for state, event in reached.items():
        note = status_note(people[event[0]])
        assert note["state"] == state and words[state] in note["text"]
        page = owner_client.get(url("person_detail", town, event[0] + 1)).content.decode()
        assert words[state] in page and url("outbreak_detail", town, row.number) in page
    caught = {event[0] for event, _state in on_day(found, day)}
    assert status_note(next(p for index, p in people.items() if index not in caught)) is None
    undo(row)
    assert status_note(people[found["events"][0][0]]) is None


@pytest.mark.django_db
def test_the_sick_look_ill_and_some_who_recover_keep_pockmarks(town):
    from world.looks import looks_of
    from world.outbreaks import illness

    row = outbreak(town)
    found = outcome(row)
    day = max(range(found["days"] + 1), key=lambda d: sum(n > 0 for n in totals(found)[d]))
    reached = {state: event for event, state in on_day(found, day)}
    people = {p.index: p for p in Person.records.filter(settlement=town).select_related("race", "profession", "character_class")}
    apply_day(row, day)
    for state in ("ill", "helpless", "recovered"):
        if state not in reached:
            continue
        person = people[reached[state][0]]
        assert illness(person) == {"disease": "slimy-doom", "infection": "contact", "state": state}
        found_looks = looks_of(person)
        if found_looks is None:  # a race without looks
            continue
        if state == "recovered":
            assert found_looks["sickness"] is None and "pockmarks" in found_looks["marks"]
        else:
            assert "sores" in found_looks["sickness"]["signs"]
    undo(row)
    assert illness(people[found["events"][0][0]]) is None


@pytest.mark.django_db
def test_the_town_chooses_how_many_help(owner_client, town):
    able = relief(town)
    data = {"disease": "rules:shakes", "measure_care": "3", "healers": "1", "measure_magic": "4", "casters": "9999"}
    page = owner_client.get(url("outbreak_create", town)).content.decode()
    assert f"of {able['healers']} healers help" in page
    answer = owner_client.post(url("outbreak_create", town), data)
    row = Outbreak.objects.get(settlement=town)
    assert row.settings["healers"] == 1 and row.settings["casters"] is None
    assert "Healers look after the sick (1 healers) from day 3" in owner_client.get(answer.url).content.decode()
    rows = {r["name"]: r for r in owner_client.get(url("outbreak_edit", town, row.number)).context["measures"]}
    assert rows["care"]["count"]["value"] == 1


@pytest.mark.django_db
def test_undo_keeps_what_was_edited_since(town):
    row = outbreak(town)
    apply_day(row, 365)
    person = Person.records.filter(settlement=town, presence="deceased", index__in=list(row.applied["people"])).first()
    assert row.applied["people"][str(person.index)]["presence"] == Presence.RESIDENT
    Person.records.filter(pk=person.pk).update(given_name="Renamed")
    Business.objects.filter(pk=town.businesses.first().pk).delete()
    undo(row)
    person.refresh_from_db()
    assert person.given_name == "Renamed" and person.presence == Presence.RESIDENT


@pytest.mark.django_db
def test_generating_again_forgets_the_outcome(owner_client, town):
    row = outbreak(town, start=("person", str(town.people.first().number)))
    other = outbreak(town, start=("district", "1"))
    apply_day(other, 365)
    town.seed += 1
    town.save()
    generate_people(town)
    row.refresh_from_db()
    other.refresh_from_db()
    assert row.lost and not row.result and not other.applied
    answer = owner_client.get(url("outbreak_detail", town, row.number))
    assert answer.status_code == 302 and answer.url.endswith("/edit/")
    assert not Person.records.filter(settlement=town, presence="deceased", died_years_ago=0).filter(
        household__isnull=False).exists()


# --- The pages -----------------------------------------------------------------------------

@pytest.mark.django_db
def test_from_the_form_to_the_outcome(owner_client, town):
    assert "Outbreaks" in owner_client.get(url("settlement_detail", town)).content.decode()
    person = town.people.first()
    page = owner_client.get(url("outbreak_create", town) + f"?kind=person&key={person.number}")
    assert person.full_name in page.content.decode()
    # The measures are filled in as this town would take them.
    suggested = suggested_measures(town)
    assert {row["name"]: row["value"] for row in page.context["measures"]} == suggested and suggested["sick_home"]
    # And they say how much the town can do.
    able = relief(town)
    assert able["healers"] and able["patients"] == 6 * able["healers"]
    assert f"at most {able['patients']} patients at a time" in page.content.decode()
    data = {"name": "", "disease": "rules:cackle-fever", "kind": "", "key": "", "days": "60", "weak_die": "0",
            "source_people": "30", "source_days": "5", "spread_household": "40", "measure_care": "10"}
    answer = owner_client.post(url("outbreak_create", town), data)
    row = Outbreak.objects.get(settlement=town)
    assert answer.url == url("outbreak_detail", town, row.number)
    assert row.name == "Cackle fever" and row.kind == "business" and row.settings["measures"]["care"] == 10
    page = owner_client.get(answer.url)
    text = page.content.decode()
    assert page.status_code == 200 and "town-map" in text and "Healers look after the sick" in text
    assert len(page.context["data"]["totals"]) == page.context["days"] + 1
    listed = owner_client.get(url("outbreak_people", town, row.number) + "?day=30&state=recovered")
    assert listed.status_code == 200 and "day 30" in listed.content.decode()
    assert {entry["state"] for entry in listed.context["rows"]} <= {"recovered"}
    for day in ("", "-1", "x", "99999999"):
        assert owner_client.get(answer.url + f"?day={day}").status_code == 200

    # Edited: the disease stays as it was, even if the rules change.
    Disease.objects.filter(slug="cackle-fever").update(dc=5)
    owner_client.post(url("outbreak_edit", town, row.number),
                      {**data, "name": "The shrieks", "disease": "kept", "kind": "district", "key": "1"})
    row.refresh_from_db()
    assert row.name == "The shrieks" and row.disease["dc"] == 16 and row.kind == "district" and not row.result


@pytest.mark.django_db
def test_wrong_input_comes_back_to_the_form(owner_client, town):
    for data in ({"disease": "rules:none"}, {"disease": "rules:shakes", "kind": "person", "key": "999999"}):
        answer = owner_client.post(url("outbreak_create", town), {**data, "name": "Kept name"})
        assert answer.status_code == 200 and "Kept name" in answer.content.decode()
    assert not town.outbreaks.exists()


@pytest.mark.django_db
def test_apply_undo_roll_again_and_delete(owner_client, town):
    row = outbreak(town)
    change = url("outbreak_change", town, row.number)
    seed = row.seed
    page = owner_client.post(change, {"do": "apply", "day": "365"}, follow=True).content.decode()
    assert "have died in the settlement" in page and "bring them back" in page
    for what in ("again", "refresh", "delete"):
        assert "Undo that first" in owner_client.post(change, {"do": what}, follow=True).content.decode()
    assert owner_client.get(url("outbreak_edit", town, row.number)).status_code == 302
    # The dead have a page like any other.
    row.refresh_from_db()
    died = [int(i) for i, fields in row.applied["people"].items() if fields.get("presence") == "resident"]
    person = Person.records.get(settlement=town, index=died[0])
    assert owner_client.get(url("person_detail", town, person.number)).status_code == 200
    assert owner_client.get(url("town_map", town)).status_code == 200
    owner_client.post(change, {"do": "undo"})
    assert town.people.filter(pk=person.pk).exists()
    owner_client.post(change, {"do": "again"})
    row.refresh_from_db()
    assert row.seed != seed and not row.result
    owner_client.post(change, {"do": "delete"})
    assert not town.outbreaks.exists()


@pytest.mark.django_db
def test_only_the_owner_sees_them(member_client, town):
    row = outbreak(town)
    for name, args in (("outbreak_list", ()), ("outbreak_create", ()), ("outbreak_starts", ()),
                       ("outbreak_detail", (row.number,)), ("outbreak_edit", (row.number,)), ("outbreak_people", (row.number,))):
        assert member_client.get(url(name, town, *args)).status_code == 404, name
    assert member_client.post(url("outbreak_change", town, row.number), {"do": "delete"}).status_code == 404
    assert member_client.get(url("outbreak_change", town, row.number)).status_code == 405


@pytest.mark.django_db
def test_a_disease_of_ones_own(owner_client, member_client, town, module_owner, django_user_model):
    owner_client.force_login(module_owner)
    data = {"name": "Grey <b>cough", "infection": "inhaled", "dc": "15", "incubation": "1d4", "damage": "1d2 Con",
            "saves_to_recover": "3"}
    page = owner_client.post(reverse("world:disease_create"), {**data, "damage": "1d2 Luck"})
    assert page.status_code == 200 and "not understood" in page.content.decode()
    owner_client.post(reverse("world:disease_create"), data)
    own = OwnDisease.objects.get()
    assert own.owner == module_owner and "Grey &lt;b&gt;cough" in owner_client.get(reverse("rules:disease_list")).content.decode()
    owner_client.post(url("outbreak_create", town), {"disease": f"own:{own.pk}", "kind": "district", "key": "1"})
    row = town.outbreaks.get()
    assert row.disease["dc"] == 15 and row.disease["saves_to_recover"] == 3
    # Somebody else neither sees nor uses nor changes it.
    other = django_user_model.objects.create_user(username="other", password="a-long-test-password-1")
    owner_client.force_login(other)
    assert "Grey" not in owner_client.get(reverse("rules:disease_list")).content.decode()
    assert owner_client.get(reverse("world:disease_edit", args=[own.pk])).status_code == 404
    assert owner_client.post(reverse("world:disease_delete", args=[own.pk])).status_code == 404
    owner_client.force_login(module_owner)
    owner_client.post(reverse("world:disease_delete", args=[own.pk]))
    assert not OwnDisease.objects.exists()
    assert owner_client.get(url("outbreak_detail", town, row.number)).status_code == 200  # it keeps the numbers


@pytest.mark.django_db
def test_a_village_and_a_city_without_people(owner_client, make_town):
    village = make_town("Smallham", 150, 3)
    row = outbreak(village, slug="mindfire")
    assert owner_client.get(url("outbreak_detail", village, row.number)).status_code == 200
    empty = make_town("Nobodyham", 150, 3, generate=False)
    assert "Generate the people first" in owner_client.get(url("outbreak_list", empty)).content.decode()
    assert owner_client.get(url("outbreak_create", empty)).status_code == 302
    city = make_town("Hugeham", 300000, 3, generate=False)
    owner_client.post(url("outbreak_create", city), {"disease": "rules:slimy-doom", "days": "90"})
    row = city.outbreaks.get()
    assert row.kind == "district"
    page = owner_client.get(url("outbreak_detail", city, row.number))
    text = page.content.decode()
    assert page.status_code == 200 and "Averages for each district" in text and "Make the deaths" not in text
    assert page.context["caught"] > 1000
    assert json.dumps(page.context["data"])
    assert Settlement.objects.get(pk=city.pk).people.count() == 0

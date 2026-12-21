"""Cults (engine/cult.py, world/cults.py, world/outbreak_views.py). What they
share with diseases is tested in test_outbreaks.py."""
import pytest
from django.urls import reverse

from engine.cult import (
    CLOSE_CIRCLES, MEASURES, SPREAD, STATES, alignment_steps, leader_dc, openness, report_chance, simulate,
    simulate_districts, steps, usual_measures, watch_strength,
)
from engine.plague import daily_counts
from rules.models import Deity
from world.character_description import DEVOUT
from world.cults import clean_cult, clean_settings, engine_settings, some_leader, suggested, temples
from world.generation import generate_people
from world.models import Outbreak, Person, Presence, Settlement
from world.outbreaks import (
    apply_day, gather, next_number, on_day, outcome, search_starts, set_start, start_target, status_note, totals, undo,
)

# --- The engine -------------------------------------------------------------------------

EVIL = {"alignment": "NE", "deity": "nerull"}
CURIOUS, MEMBER, FANATIC, LEFT, ARRESTED = range(5)


def crowd(count=600, **changes):
    """Adults in households of two and districts of a hundred."""
    return {i: {"will": 0, "cha": 10, "level": 1, "alignment": "N", "deity": "", "devout": False, "poor": False,
                "bereaved": False, "personality": "ISTJ", "household": i // 2, "family": [(i + 50) % count],
                "work": i % 30, "visits": [i % 6], "district": i // 100, **changes} for i in range(count)}


def run(people=None, cult=EVIL, seed=1, start=None, measures=None, friends=None, **changes):
    people = people or crowd()
    settings = {**clean_settings({"dc": 15, "measures": measures or {}}), **changes}
    return simulate(seed, people, cult, settings, start or {"person": 0},
                    friends or (lambda index: [(index + 7) % len(people)]))


def reached(**changes):
    return sum(len(run(seed=seed, **changes)["events"]) for seed in range(6))


def test_the_same_seed_gives_the_same_cult():
    assert run() == run() and run() != run(seed=2)


def test_the_stages_follow_each_other():
    found = run(seed=5, measures={"arrests": 0}, watch=5)
    assert len(found["events"]) > 100 and found["events"][0] == [0, 0, None, "start", found["events"][0][4]]
    follows = {CURIOUS: {MEMBER, LEFT}, MEMBER: {FANATIC, LEFT, ARRESTED}, FANATIC: {ARRESTED}, LEFT: set(), ARRESTED: set()}
    seen, states = set(), set()
    for index, week, source, circle, rows in found["events"]:
        assert index not in seen and (source is None or source in seen)
        seen.add(index)
        assert rows[0] == [week, FANATIC if index == 0 else CURIOUS]
        for (before, old), (after, new) in zip(rows, rows[1:]):
            assert before < after <= found["days"] and new in follows[old]
            assert new != FANATIC or after - before >= 4
            assert new != ARRESTED or after >= found["discovered"]
        states |= {state for _week, state in rows}
    assert states == set(range(5))


def test_counts_agree_with_the_steps():
    people, found = crowd(), run()
    rows = daily_counts(found["events"], found["days"], {i: p["district"] for i, p in people.items()}, steps)
    for week in (0, 10, found["days"]):
        assert sum(sum(days[week]) for days in rows.values()) == sum(event[1] <= week for event in found["events"])


def test_who_is_open_to_it():
    plain = crowd(1)[0]
    base = openness(plain, EVIL)
    assert [alignment_steps("LG", other) for other in ("LG", "NG", "CG", "CE")] == [0, 1, 2, 4]
    assert openness({**plain, "alignment": "NE"}, EVIL) < base < openness({**plain, "alignment": "LG"}, EVIL)
    assert openness({**plain, "deity": "nerull"}, EVIL) < base < openness({**plain, "deity": "pelor"}, EVIL)
    assert openness({**plain, "deity": "pelor", "devout": True}, EVIL) > openness({**plain, "deity": "pelor"}, EVIL)
    for change in ({"poor": True}, {"bereaved": True}, {"personality": "INFJ"}):
        assert openness({**plain, **change}, EVIL) < base, change
    assert leader_dc({"level": 6, "cha": 18}) == 17


def test_who_tells_the_watch():
    plain = crowd(1)[0]
    good, lawless = {**plain, "alignment": "LG"}, {**plain, "alignment": "CE"}
    assert report_chance(good, EVIL, 50) > report_chance(plain, EVIL, 50) > report_chance(lawless, EVIL, 50)
    assert report_chance(plain, {"alignment": "NG"}, 50) < report_chance(plain, EVIL, 50)
    assert report_chance(good, EVIL, 100) == 0 < report_chance(good, EVIL, 0)


def test_what_helps_and_what_hinders_it():
    usual = reached()
    assert reached(people=crowd(will=8)) < usual / 3
    assert reached(dc=10) < usual < reached(dc=19)
    for measure in ("arrests", "sermons"):
        assert reached(measures={measure: 0}, watch=10, secrecy=0) < reached(secrecy=0), measure
    quiet = {"spread": {**SPREAD, **dict.fromkeys((*CLOSE_CIRCLES, "work", "district", "town"), 0), "visits": 2}}
    assert reached(measures={"close_visits": 0}, secrecy=0, **quiet) < reached(secrecy=0, **quiet)
    assert not any(event[3] == "friends" for event in run(spread={**SPREAD, "friends": 0})["events"])


def test_people_who_serve_customers_are_sought_out_and_reach_many():
    people = crowd()
    for i, person in people.items():
        person.update(work="inn" if i < 6 else f"alone {i}", visits=["inn"], household=i, family=[], district=None)
    circle = {**dict.fromkeys(SPREAD, 0)}

    def events(start, **spread):
        return [event for seed in range(30) for event in run(
            people, seed=seed, start={"person": start}, friends=lambda index: (), secrecy=0, weeks=8,
            spread={**circle, **spread})["events"] if event[0] != start]
    assert sum(e[2] == 0 for e in events(0, visits=0.3)) > 2 * sum(e[2] == 300 for e in events(300, visits=0.3))
    for i in range(100):
        people[i]["work"] = "inn"
    met = events(300, town=1)  # anyone in town: one in six works at the inn
    assert sum(event[0] < 100 for event in met) > 0.2 * len(met) > 40


def test_only_those_who_hear_the_sermons_are_warned():
    def count(hearing):
        return reached(measures={"sermons": 0}, secrecy=0, hearing=hearing)
    assert count(1) < count(0.3) and count(0) == reached(secrecy=0)


def test_a_secret_cult_is_found_later():
    assert run(secrecy=100)["discovered"] is None
    assert run(secrecy=0)["discovered"] is not None


def test_a_preacher_needs_no_leader():
    people = crowd()
    found = run(people, start={"place": "x", "pool": list(range(100))}, source_people=20)
    first = [event for event in found["events"] if event[3] == "start"]
    assert first and all(event[2] is None and event[0] < 100 and event[1] < 4 for event in first)
    nobody = run(crowd(will=40), start={"place": "x", "pool": [1, 2]}, dc=5)
    assert len(nobody["events"]) < 10  # a 1 always fails


def test_a_city_without_people_goes_by_districts():
    sizes = {n: 5000 for n in range(1, 31)}
    settings = clean_settings({"dc": 18, "source_people": 30, "secrecy": 0, "watch": 60})
    found = simulate_districts(sizes, EVIL, settings, 3)
    assert found == simulate_districts(sizes, EVIL, settings, 3) and found["discovered"] is not None
    assert all(len(rows) == found["days"] + 1 for rows in found["districts"].values())
    assert all(0 <= sum(row) <= 5003 and min(row) >= 0 for rows in found["districts"].values() for row in rows)
    early = {n: sum(rows[6]) for n, rows in found["districts"].items()}
    assert max(early, key=early.get) == 3
    hunted = simulate_districts(sizes, EVIL, {**settings, "measures": dict.fromkeys(MEASURES, 0)}, 3)

    def faithful(result):
        return sum(sum(rows[-1][1:3]) for rows in result["districts"].values())
    assert faithful(hunted) < faithful(found)
    assert sum(rows[-1][ARRESTED] for rows in hunted["districts"].values()) > 0


def test_the_usual_measures_fit_the_town():
    middle = {"development": 50, "militarization": 50, "religiosity": 50}
    plain = usual_measures(middle, ())
    assert plain["arrests"] is not None and plain["sermons"] is not None and plain["close_visits"] is None
    assert usual_measures({**middle, "militarization": 90}, ())["close_visits"]
    assert usual_measures({**middle, "religiosity": 10}, ())["sermons"] is None
    assert usual_measures(middle, (), temples=False)["sermons"] is None
    assert usual_measures({**middle, "development": 5, "militarization": 5}, ())["arrests"] is None
    for value in (0, 100):
        for tags in ((), ("holy-city",)):
            assert all(week is None or 0 <= week <= 10 for week in usual_measures(dict.fromkeys(middle, value), tags).values())
    assert watch_strength(8000, 90) > watch_strength(8000, 10) > watch_strength(300, 10) > 0


# --- In a settlement ----------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Cultham", 2500, 47)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def url(name, town, *args):
    return reverse(f"world:{name}", args=[town.pk, *args])


def cult(town, deity="pelor", start=None, seed=1, alignment="", **changes):
    row = Outbreak(settlement=town, number=next_number(town), name="Test", seed=seed, what="cult",
                   cult=clean_cult({"deity": deity, "alignment": alignment}),
                   settings={**clean_settings({"dc": 18}), **changes})
    kind, key = start or some_leader(town, row.cult, seed)
    set_start(row, kind, key, start_target(town, kind, key, "cult"))
    row.save()
    return row


def faiths(town):
    return list(Person.records.filter(settlement=town).order_by("index").values("index", "deity", "alignment", "presence"))


@pytest.mark.django_db
def test_input_is_cleaned():
    pelor = Deity.objects.get(slug="pelor")
    assert clean_cult({"deity": "pelor"}) == {"deity": "pelor", "deity_name": pelor.name, "cause": "", "alignment": "NG"}
    assert clean_cult({"deity": "pelor", "alignment": "LE"})["alignment"] == "LE"
    assert clean_cult({"deity": "nobody", "alignment": "XX", "cause": " x "}) == {
        "deity": "", "deity_name": "", "cause": "x", "alignment": "NE"}
    kept = clean_settings({"weeks": "900", "dc": "99", "secrecy": "-4", "watch": "x", "spread": {"friends": "400"},
                           "measures": {"arrests": "3", "sermons": ""}})
    assert kept["weeks"] == 52 and kept["dc"] == 40 and kept["secrecy"] == 0 and kept["watch"] == 2
    assert kept["spread"] == {**SPREAD, "friends": 100}
    assert kept["measures"] == {"arrests": 3, "sermons": None, "close_visits": None}
    assert clean_settings({})["dc"] is None
    assert clean_settings(kept) == kept


@pytest.mark.django_db
def test_only_adults_are_reached(town):
    before = faiths(town)
    row = cult(town)
    found = outcome(row)
    adults = set(town.people.values_list("index", flat=True))
    assert len(found["events"]) > 50 and {event[0] for event in found["events"]} <= adults
    assert found["people"] == len(adults) and faiths(town) == before
    assert sum(totals(found)[-1]) == len(found["events"])
    assert {event[3] for event in found["events"]} >= {"start", "family", "friends"}
    assert outcome(Outbreak.objects.get(pk=row.pk)) == found
    child = Person.records.filter(settlement=town, presence=Presence.CHILD).first()
    assert start_target(town, "person", str(child.number)) and not start_target(town, "person", str(child.number), "cult")
    assert search_starts(town, f"#{child.number}") and not search_starts(town, f"#{child.number}", "cult")


@pytest.mark.django_db
def test_the_will_save_follows_the_rules(town):
    person = town.people.order_by("index").first()
    Person.records.filter(pk=person.pk).update(
        class_levels=[{"class": "cleric", "levels": 6}], wis_score=16, race=person.race)
    before = gather(town)[0][person.index]["will"]
    Person.records.filter(pk=person.pk).update(class_levels=[{"class": "fighter", "levels": 6}])
    after = gather(town)[0][person.index]["will"]
    assert before - after == 3 and before >= 8  # +5 or +2 at 6th level, +3 for Wisdom


@pytest.mark.django_db
def test_a_drawn_leader_fits_the_cult(town):
    for alignment in ("NG", "LE"):
        kind, key = some_leader(town, {"alignment": alignment}, 3)
        leader = Person.records.get(settlement=town, index=int(key) - 1)
        assert kind == "person" and alignment_steps(leader.alignment, alignment) <= 1


@pytest.mark.django_db
def test_it_may_start_with_a_preacher_in_a_place(town):
    business = town.businesses.filter(business_type__slug="taverns-restaurants").select_related("business_type").first()
    for start in (("business", f"{business.business_type.slug}#{business.number}"), ("place", "0"), ("district", "1")):
        found = outcome(cult(town, start=start, source_people=30))
        assert found["events"][0][2] is None and found["events"][0][3] == "start", start


@pytest.mark.django_db
def test_the_faith_can_be_made_real_and_undone(town):
    before = faiths(town)
    row = cult(town, deity="erythnul", dc=24)
    found = outcome(row)
    week = found["days"]
    states = {event[0]: state for event, state in on_day(found, week)}
    assert list(states.values()).count("member") and list(states.values()).count("fanatic")
    count = apply_day(row, week)
    assert count and row.applied["count"] == count == len(row.applied["people"])
    old = {entry["index"]: entry for entry in before}
    kept = changed = 0
    for person in town.people.select_related("deity", "character_class"):
        state = states.get(person.index)
        devout = {step["class"] for step in person.class_levels} & DEVOUT or person.character_class.slug in DEVOUT
        if state not in ("member", "fanatic") or devout:
            assert (person.deity_id, person.alignment) == (old[person.index]["deity"], old[person.index]["alignment"])
            kept += 1
            continue
        assert person.deity.slug == "erythnul"
        if state == "member":
            assert person.alignment == old[person.index]["alignment"]
        else:
            allowed = person.character_class.allowed_alignments
            assert person.alignment == "CE" or (allowed and "CE" not in allowed) or len(person.class_levels) > 1
            changed += 1
    assert kept and changed
    assert apply_day(cult(town, seed=2), 52) is None  # one at a time
    assert undo(Outbreak.objects.get(pk=row.pk)) and faiths(town) == before


@pytest.mark.django_db
def test_everyone_reached_has_a_note_while_it_is_real(owner_client, town):
    row = cult(town, secrecy=0, watch=10, measures={"arrests": 0, "sermons": None, "close_visits": None})
    found = outcome(row)
    reached = {state: event for event, state in on_day(found, 52)}
    assert set(reached) >= {"member", "fanatic", "left", "arrested"}
    apply_day(row, 52)
    words = {"curious": "Curious about", "member": "Member of", "fanatic": "Fanatic of", "left": "Turned away from",
             "arrested": "Arrested in week"}
    leader = found["events"][0][0]
    for state, event in reached.items():
        if event[0] == leader:
            continue
        page = owner_client.get(url("person_detail", town, event[0] + 1)).content.decode()
        assert f"{words[state]}" in page and "Approached by" in page
    assert "eader of “Test”" in status_note(Person.records.get(settlement=town, index=leader))["text"]
    undo(row)
    assert status_note(Person.records.get(settlement=town, index=leader)) is None


@pytest.mark.django_db
def test_the_town_chooses_how_many_temples_preach(owner_client, town):
    total = temples(town)
    assert total > 1
    assert f"of {total} shrines, chapels and temples preach" in owner_client.get(url("cult_create", town)).content.decode()
    data = {"deity": "pelor", "measure_sermons": "0", "temples": "1"}
    answer = owner_client.post(url("cult_create", town), data)
    row = Outbreak.objects.get(settlement=town)
    assert row.settings["temples"] == 1 and engine_settings(row)["hearing"] == 1 / total
    assert owner_client.get(answer.url).status_code == 200
    owner_client.post(url("outbreak_edit", town, row.number), {**data, "temples": str(total)})
    row.refresh_from_db()
    assert row.settings["temples"] is None and engine_settings(row)["hearing"] == 1


@pytest.mark.django_db
def test_a_cult_without_a_deity_changes_only_the_fanatics(town):
    row = cult(town, deity="", alignment="CN", dc=24)
    before = faiths(town)
    assert apply_day(row, 0) is not None  # at most its leader
    undo(row)
    assert apply_day(row, 52)
    assert all(set(fields) == {"alignment"} for fields in row.applied["people"].values())
    assert [entry["deity"] for entry in faiths(town)] == [entry["deity"] for entry in before]


# --- The pages -----------------------------------------------------------------------------

@pytest.mark.django_db
def test_from_the_form_to_the_outcome(owner_client, town):
    person = town.people.first()
    shown = owner_client.get(url("person_detail", town, person.number)).content.decode()
    assert "Start a cult here" in shown
    page = owner_client.get(url("cult_create", town) + f"?kind=person&key={person.number}")
    text = page.content.decode()
    assert page.status_code == 200 and person.full_name in text and "Pelor" in text
    wanted = suggested(town)
    assert {row["name"]: row["value"] for row in page.context["measures"]} == wanted["measures"]
    assert page.context["values"]["settings"]["watch"] == wanted["watch"]
    data = {"name": "", "deity": "pelor", "alignment": "NG", "cause": "Bread for all", "kind": "", "key": "", "dc": "20",
            "weeks": "40", "secrecy": "0", "watch": "3", "measure_arrests": "2"}
    answer = owner_client.post(url("cult_create", town), data)
    row = Outbreak.objects.get(settlement=town)
    assert answer.url == url("outbreak_detail", town, row.number)
    assert row.what == "cult" and row.name == "The cult of Pelor" and row.kind == "person" and row.settings["weeks"] == 40
    page = owner_client.get(answer.url)
    text = page.content.decode()
    assert page.status_code == 200 and "town-map" in text and "Bread for all" in text and "By week 40" in text
    assert "The watch arrests members: 2 weeks later." in text and "infected" not in text and "deaths" not in text
    assert page.context["data"]["states"] == STATES and page.context["data"]["events"]
    listed = owner_client.get(url("outbreak_people", town, row.number) + "?day=30&state=member")
    assert "by week 30" in listed.content.decode() and {r["state"] for r in listed.context["rows"]} == {"member"}
    assert "Cult: Pelor (NG)" in owner_client.get(url("outbreak_list", town)).content.decode()

    edit = url("outbreak_edit", town, row.number)
    assert "Edit the cult" in owner_client.get(edit).content.decode()
    owner_client.post(edit, {**data, "name": "The Loaf", "deity": "", "alignment": "CG", "kind": "district", "key": "1"})
    row.refresh_from_db()
    assert row.name == "The Loaf" and row.kind == "district" and row.cult["alignment"] == "CG" and not row.result
    assert "A preacher from elsewhere" in owner_client.get(answer.url).content.decode()


@pytest.mark.django_db
def test_wrong_input_comes_back_to_the_form(owner_client, town):
    child = Person.records.filter(settlement=town, presence=Presence.CHILD).first()
    answer = owner_client.post(url("cult_create", town), {"name": "Kept name", "kind": "person", "key": str(child.number)})
    assert answer.status_code == 200 and "Kept name" in answer.content.decode() and not town.outbreaks.exists()
    found = owner_client.get(url("outbreak_starts", town) + f"?what=cult&q={child.number}").json()["found"]
    assert not any(entry["kind"] == "person" for entry in found)


@pytest.mark.django_db
def test_apply_and_undo_from_the_page(owner_client, town):
    row = cult(town, deity="erythnul", dc=24)
    change = url("outbreak_change", town, row.number)
    page = owner_client.post(change, {"do": "apply", "day": "52"}, follow=True).content.decode()
    assert "have taken the cult" in page and "old faith back" in page
    assert "Undo that first" in owner_client.post(change, {"do": "again"}, follow=True).content.decode()
    other = cult(town, seed=2)
    assert "Another outbreak or cult is real" in owner_client.get(url("outbreak_detail", town, other.number)).content.decode()
    assert "had before" in owner_client.post(change, {"do": "undo"}, follow=True).content.decode()
    assert "The cult was deleted" in owner_client.post(change, {"do": "delete"}, follow=True).content.decode()


@pytest.mark.django_db
def test_cults_belong_to_the_owner(client, town, django_user_model):
    row = cult(town)
    assert client.get(url("cult_create", town)).status_code == 302
    client.force_login(django_user_model.objects.create_user("stranger", password="x"))
    for name, args in (("cult_create", ()), ("outbreak_detail", (row.number,)), ("outbreak_edit", (row.number,))):
        assert client.get(url(name, town, *args)).status_code == 404


@pytest.mark.django_db
def test_generating_again_forgets_the_outcome(town):
    row = cult(town, start=("district", "1"), deity="erythnul", dc=24)
    apply_day(row, 52)
    town.seed += 1
    town.save()
    generate_people(town)
    row.refresh_from_db()
    assert not row.result and not row.applied and outcome(row)


@pytest.mark.django_db
def test_a_city_without_generated_people(owner_client, module_owner):
    city = Settlement.objects.create(owner=module_owner, name="Great Cult", population=150000, seed=5)
    answer = owner_client.post(url("cult_create", city), {"deity": "", "alignment": "CN", "dc": "18", "source_people": "50"})
    row = Outbreak.objects.get(settlement=city)
    assert row.kind == "district" and row.name == "The cult"
    page = owner_client.get(answer.url)
    assert page.status_code == 200 and "Averages for each district" in page.content.decode()
    assert sum(page.context["data"]["totals"][-1]) > 100 and not page.context["data"]["events"]

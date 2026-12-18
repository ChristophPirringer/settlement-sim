"""Daily schedules (engine/schedules.py, world/schedules.py,
world/schedule_views.py, the map's time of day)."""
import json

import pytest
from django.urls import reverse

from engine import schedules as engine
from engine.schedules import DAY, OPENING, Town, day_kind, is_open, plan_day, settle_visits

# --- The engine -------------------------------------------------------------------------

TOWN = Town({"drink": [(1, 1, "evening"), (2, 2, "always")], "daily": [(3, 1, "early"), (4, 1, "shop")],
             "care": [(5, 1, "day")], "goods": [(6, 1, "shop")], "services": [(7, 1, "shop")],
             "entertainment": [(8, 1, "evening")], "night": [(9, 1, "night")], "official": [(12, 2, "office")]},
            {10: [(11, 1)]}, True)
HOURS = {1: "evening", 2: "always", 3: "early", 4: "shop", 5: "day", 6: "shop", 7: "shop", 8: "evening",
         9: "night", 11: "temple", 12: "office"}


def _person(index=1, **extra):
    person = {"id": index, "index": index, "race": "human", "age_group": "adult", "classes": {"expert"},
              "category": "craft", "workplace": 4, "workplace_hours": "shop", "deity": 10, "faith_town": True,
              "personality": "ESTJ", "alignment": "LG", "wealth": 0.5, "district": 1, "shift": 1,
              "friends": [(index + 1, 1)]}
    person.update(extra)
    return person


def _whole(blocks):
    assert blocks[0][0] == 0 and blocks[-1][1] == DAY
    assert all(a[1] == b[0] for a, b in zip(blocks, blocks[1:])), blocks
    assert all(block[0] < block[1] for block in blocks)


def _at(blocks, minute):
    return next(block for block in blocks if block[0] <= minute < block[1])


def test_a_plan_covers_the_day_and_follows_from_its_day_number():
    for index in range(40):
        for kind in engine.DAY_KINDS:
            _whole(plan_day(5, 3, kind, _person(index), TOWN))
    assert plan_day(5, 3, "ordinary", _person(), TOWN) == plan_day(5, 3, "ordinary", _person(), TOWN)
    days = {tuple(plan_day(5, day, "ordinary", _person(), TOWN)) for day in range(1, 8)}
    assert len(days) > 4


def test_people_work_when_their_workplace_is_open_and_rest_on_a_rest_day():
    worked = 0
    for index in range(60):
        blocks = plan_day(9, 1, "ordinary", _person(index), TOWN)
        if any(block[2] == "work" for block in blocks):
            worked += 1
            assert _at(blocks, 10 * 60)[2:4] == ("work", "business") or _at(blocks, 10 * 60)[2] == "meal"
            assert _at(blocks, 3 * 60)[2] == "sleep"
        rest = plan_day(9, 1, "rest", _person(index), TOWN)
        assert not any(block[2] == "work" for block in rest)
    assert worked >= 50   # a day off now and then
    baker = plan_day(9, 1, "ordinary", _person(workplace_hours="early"), TOWN)
    assert _at(baker, 5 * 60)[2] == "work" and _at(baker, 21 * 60)[2] == "sleep"
    # The watch works on a rest day too, by its shift; half of it on the streets.
    night = plan_day(9, 1, "rest", _person(work_hours="patrol", workplace_hours="always", shift=2), TOWN)
    assert _at(night, 2 * 60)[2] == "work" and _at(night, 10 * 60)[2] == "sleep"
    assert {block[3] for block in night if block[2] == "work"} == {"business", "streets"}
    farmer = plan_day(9, 1, "ordinary", _person(workplace=None, workplace_hours=None, category="farming"), TOWN)
    assert any(block[2] == "work" and block[3] == "fields" for block in farmer)


def test_customers_come_only_while_a_business_is_open():
    for index in range(150):
        for kind in ("ordinary", "market", "festival"):
            for start, end, activity, where, ref in plan_day(2, index, kind, _person(index, wealth=index / 150), TOWN):
                if where == "business" and activity in ("errand", "eat-out", "drink", "entertainment", "night-out",
                                                         "care"):
                    assert is_open(HOURS[ref], start) and is_open(HOURS[ref], (end - 1) % DAY), (activity, ref, start)


def test_elves_trance_four_hours_and_the_sick_stay_in_bed():
    elf = plan_day(4, 1, "ordinary", _person(race="elf"), TOWN)
    assert sum(b - a for a, b, activity, *_rest in elf if activity == "trance") <= 4 * 60 + 30
    assert not any(block[2] == "sleep" for block in elf)
    sick = plan_day(4, 1, "ordinary", _person(sick=True), TOWN)
    assert {block[2] for block in sick} <= {"sleep", "ill", "care"}


def test_a_visit_goes_only_to_someone_at_home_then():
    people = {index: _person(index, friends=[(other, 1) for other in range(40) if other != index])
              for index in range(40)}
    firsts = {index: plan_day(8, 1, "ordinary", person, TOWN) for index, person in people.items()}
    plans = dict(firsts)
    settle_visits(8, {}, plans, {index: person["friends"] for index, person in people.items()})
    visits = [(index, block) for index, blocks in plans.items() for block in blocks if block[2] == "visit"]
    assert visits
    for index, (start, end, _activity, where, host) in visits:
        assert where == "visit" and host != index
        assert engine.at_home_through(firsts[host], start, end)
    for blocks in plans.values():
        _whole(blocks)
        assert all(block[3] is not None for block in blocks)


def test_the_kind_of_day_follows_from_the_town():
    kinds = [day_kind(3, day) for day in range(1, 400)]
    assert kinds == [day_kind(3, day) for day in range(1, 400)]
    assert kinds.count("ordinary") > 200 and {"market", "holy", "rest", "festival"} <= set(kinds)
    assert "market" not in {day_kind(3, day, market=False) for day in range(1, 400)}
    assert "holy" not in {day_kind(3, day, holy=False) for day in range(1, 400)}


def test_rules_data_has_hours_for_every_business_type_and_profession(srd_loaded):
    from rules.models import BusinessType, Profession

    for business in BusinessType.objects.all():
        assert business.hours in OPENING
        assert business.customers in ("",) + engine.CUSTOMERS
    assert BusinessType.objects.get(slug="bakers").hours == "early"
    assert BusinessType.objects.get(slug="taverns-restaurants").customers == "drink"
    assert BusinessType.objects.get(slug="inns").hours == "always"
    assert Profession.objects.get(slug="watchman").work_hours == "patrol"
    assert set(Profession.objects.values_list("work_hours", flat=True)) <= {""} | set(engine.WORK_HOURS)


# --- The settlement -------------------------------------------------------------------------


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Tagesheim", 1600, 31)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def _decoded(day, pk):
    from world.schedules import ACTIVITY_CODES, WHERE_CODES

    flat = day.plans[pk]
    starts = [flat[k] for k in range(0, len(flat), 4)]
    return [(start, end, ACTIVITY_CODES[flat[k + 1]], WHERE_CODES[flat[k + 2]], flat[k + 3] or None)
            for k, (start, end) in zip(range(0, len(flat), 4), zip(starts, starts[1:] + [DAY]))]


@pytest.mark.django_db
def test_the_person_page_and_the_map_show_the_same_day(town):
    from world import schedules
    from world.models import Person

    state = schedules.town_day_state(town)
    assert state["status"] == "ready"
    day = state["day"]
    facts = schedules.Facts(town)
    friends = facts.friends()
    people = list(Person.objects.filter(settlement=town).exclude(age_group="child").order_by("pk")[:25])
    for person in people:
        firsts = {pk: facts.first(pk) for pk in {person.pk} | {o for o, _w in friends.get(person.pk, ())}}
        mine = engine.resolve_visits(facts.seed, facts.day_of[person.pk], person.pk, firsts[person.pk],
                                     friends.get(person.pk, ()), firsts)
        assert _decoded(day, person.pk) == [(a, b, act, where, ref or None) for a, b, act, where, ref in mine]


@pytest.mark.django_db
def test_the_map_counts_everyone_once(town):
    from world import schedules
    from world.models import Person

    day = schedules.town_day_state(town)["day"]
    adults = Person.objects.filter(settlement=town).exclude(age_group="child").count()
    for slot in (4, 16, 24, 37, 44):
        found = day.at(slot)
        assert sum(found["totals"].values()) == adults
        assert sum(row[1] for row in found["lots"]) <= adults
        assert all(0 <= dot[2] < len(schedules.DOT_KINDS) for dot in found["dots"])
    night, noon = day.at(4), day.at(24)
    assert night["totals"].get("asleep", 0) > adults * 0.8
    assert noon["totals"].get("asleep", 0) < adults * 0.1


@pytest.mark.django_db
def test_the_person_page_has_a_day_and_another_day_changes_only_theirs(owner_client, town):
    from world.models import Person

    person, other = Person.objects.filter(settlement=town, workplace__isnull=False).order_by("pk")[:2]
    url = reverse("world:person_detail", args=[town.pk, person.number])
    page = owner_client.get(url).content.decode()
    assert 'id="day"' in page and "Daily life" in page and "Another day" in page
    assert "Back to the town&#x27;s day" not in page
    assert '<details class="day-details">' in page and "Saves</h2>" in page  # folded until opened
    response = owner_client.post(reverse("world:person_another_day", args=[town.pk, person.number]))
    assert response.status_code == 302 and response["Location"].endswith("#day")
    person.refresh_from_db()
    other.refresh_from_db()
    assert person.day and person.day != town.day and other.day is None
    page = owner_client.get(response["Location"]).content.decode()
    assert "a day of their own" in page and '<details class="day-details" open>' in page
    owner_client.post(reverse("world:person_another_day", args=[town.pk, person.number]), {"back": "1"})
    person.refresh_from_db()
    assert person.day is None


@pytest.mark.django_db
def test_the_map_answers_for_a_time_of_day(owner_client, town):
    page = owner_client.get(reverse("world:town_map", args=[town.pk])).content.decode()
    assert 'id="map-day"' in page and "day_map.js" in page
    answer = owner_client.get(reverse("world:map_day", args=[town.pk]), {"t": 36}).json()
    assert answer["status"] == "ready" and answer["t"] == 36 and answer["kind"]
    assert answer["dots"] and "lots" not in answer
    assert owner_client.get(reverse("world:map_day", args=[town.pk]), {"t": 48}).status_code == 404
    dot = answer["dots"][0]
    who = owner_client.get(reverse("world:map_day_person", args=[town.pk, dot[3]]), {"t": 36}).json()
    assert who["name"] and who["url"]
    from world import schedules

    inside = schedules.cached_day(town.pk).at(36)["lots"][0]
    building = owner_client.get(reverse("world:map_building", args=[town.pk, inside[0]]), {"t": 36}).json()
    assert building["now"]["time"] == "18:00"
    assert len(building["now"]["rows"]) + building["now"]["more"] == inside[1]


@pytest.mark.django_db
def test_a_new_day_for_the_town_ends_everyones_own_day(owner_client, town):
    from world.models import Person

    person = Person.objects.filter(settlement=town).first()
    Person.objects.filter(pk=person.pk).update(day=77)
    before = town.day
    response = owner_client.post(reverse("world:map_new_day", args=[town.pk]))
    assert response.json()["day"] == before + 1
    town.refresh_from_db()
    assert town.day == before + 1
    assert not Person.records.filter(settlement=town).exclude(day=None).exists()


@pytest.mark.django_db
def test_only_the_owner_sees_the_day(client, town, django_user_model):
    stranger = django_user_model.objects.create_user("stranger", password="x")
    client.force_login(stranger)
    assert client.get(reverse("world:map_day", args=[town.pk]), {"t": 10}).status_code == 404
    assert client.post(reverse("world:map_new_day", args=[town.pk])).status_code == 404


@pytest.mark.django_db
def test_a_large_town_makes_its_day_in_the_background(town, monkeypatch):
    from world import schedules

    started = []

    class Thread:
        def __init__(self, target, args, **_kwargs):
            started.append(args)

        def start(self):
            pass

        def is_alive(self):
            return True

    monkeypatch.setattr(schedules, "RUN_INLINE", False)
    monkeypatch.setattr(schedules, "INLINE_MOST", 10)
    monkeypatch.setattr(schedules.threading, "Thread", Thread)
    assert schedules.town_day_state(town) == {"status": "making"}
    assert schedules.town_day_state(town) == {"status": "making"}
    assert len(started) == 1
    schedules._running.clear()

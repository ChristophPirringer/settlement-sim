"""Settlement roles: the catalogue data, who holds which office, the pages
(engine/roles.py, world/generation.py, world/role_views.py)."""
import json
import random
from collections import Counter
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from engine.parameters import PARAMETERS, TAGS, with_defaults
from engine.roles import (
    ROLE_LIMIT, SIZES, assign_holders, effective_seats, role_score, seat_counts, successor_stops,
    validate_role_data,
)
from rules.models import Role
from world.models import Office, Person, Settlement, Vacancy

DATA = Path(__file__).resolve().parent.parent / "rules" / "data" / "srd"
ROLES = json.loads((DATA / "roles.json").read_text(encoding="utf-8"))


# The data ------------------------------------------------------------------------

def test_the_catalogue_lists_every_size_and_its_head():
    for size in SIZES.values():
        here = [r for r in ROLES if size in r["seats"]]
        assert here, size
        # Every size has someone in charge.
        assert any(r["category"] == "government" and r["seats"][size][0] >= 1 for r in here)


def test_the_role_data_is_valid_and_points_to_known_entries():
    names = {name: json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
             for name in ("classes", "professions", "businesses")}
    classes = {c["slug"] for c in names["classes"]}
    professions = {p["slug"] for p in names["professions"]}
    categories = {p["category"] for p in names["professions"]}
    businesses = {b["slug"] for b in names["businesses"]}
    for role in ROLES:
        validate_role_data(role["seats"], role["qualities"], role["rules"], PARAMETERS, TAGS)
        assert set(role["npc_classes"] + role["pc_classes"]) <= classes, role["slug"]
        assert set(role["professions"]) <= professions, role["slug"]
        assert set(role["profession_categories"]) <= categories, role["slug"]
        assert set(role["businesses"]) <= businesses, role["slug"]
        assert not role["requires_business"] or role["businesses"], role["slug"]


def test_successors_exist_and_have_no_cycles():
    by_slug = {r["slug"]: r for r in ROLES}
    for role in ROLES:
        assert role["importance"] in (1, 2, 3)
        seen, slug = set(), role["slug"]
        while by_slug[slug].get("successor"):
            assert slug not in seen, role["slug"]
            seen.add(slug)
            slug = by_slug[slug]["successor"]
            assert slug in by_slug, role["slug"]
    assert any(r["importance"] == 1 for r in ROLES)


def test_roles_are_cumulative_and_grow():
    seats = {"village": [0, 1], "small-town": [1, 2]}
    assert effective_seats(seats, "thorp") is None                      # not yet
    assert effective_seats(seats, "village") == (0, 1, False)           # listed: kept
    assert effective_seats(seats, "small-town") == (1, 2, False)
    low, high, carried = effective_seats(seats, "large-town")           # carried and grown
    assert carried and (low, high) == (2, 3)
    assert effective_seats(seats, "metropolis")[:2] == (4, 8)           # capped at x4
    assert effective_seats({"village": [0, 0]}, "small-town")[1] == 1   # always one seat
    # The successor takes over from where it is first listed.
    assert effective_seats({"thorp": [1, 1]}, "hamlet", stop=2)[:2] == (1, 1)   # one office stays one
    assert effective_seats({"thorp": [1, 1]}, "village", stop=2) is None
    stops = successor_stops([{"slug": "headman", "seats": {"thorp": [1, 1]}, "successor": "mayor"},
                             {"slug": "mayor", "seats": {"village": [1, 1]}, "successor": ""}])
    assert stops == {"headman": 2}


def test_no_role_is_lost_in_a_larger_settlement():
    """What a village can have, a small town can have too (unless a successor
    took the role over)."""
    stops = successor_stops(ROLES)
    order = list(SIZES.values())
    for role in ROLES:
        for small, large in zip(order, order[1:]):
            if effective_seats(role["seats"], small, stops.get(role["slug"])) and \
                    stops.get(role["slug"]) != order.index(large):
                assert effective_seats(role["seats"], large, stops.get(role["slug"])), (role["slug"], large)
    physician = next(r for r in ROLES if r["slug"] == "physician")
    assert effective_seats(physician["seats"], "small-town", stops.get("physician"))


@pytest.mark.parametrize("seats, qualities, rules", [
    ({}, [], []),
    ({"village": [2, 1]}, [], []),
    ({"hamlet": [0, 0]}, [], []),
    ({"town": [1, 1]}, [], []),
    ({"village": [1, 1]}, ["handsome"], []),
    ({"village": [1, 1]}, [], [{"parameter": "luck", "strength": 2}]),
    ({"village": [1, 1]}, [], [{"boost_tag": "swamp", "strength": 2}]),
    ({"village": [1, 1]}, [], [{"strength": 2}]),
])
def test_broken_role_data_is_refused(seats, qualities, rules):
    with pytest.raises(ValueError):
        validate_role_data(seats, qualities, rules, PARAMETERS, TAGS)


# The engine ----------------------------------------------------------------------

def role(slug="mayor", seats=None, **extra):
    return {"slug": slug, "seats": seats or {"village": [1, 1]}, "npc_classes": ["aristocrat", "expert"],
            "pc_classes": ["bard"], "professions": [], "profession_categories": [], "businesses": [],
            "requires_business": False, "qualities": [], "rules": [], **extra}


def person(cls="commoner", level=1, **extra):
    return {"class": cls, "level": level, "profession": None, "profession_category": None, "owns": set(),
            "works": None, "age_group": "adult", "wealth": 10, "deity": True, **extra}


def test_seats_follow_the_ranges_and_workplaces():
    roles = [role("mayor"), role("council", {"village": [4, 8]}),
             role("innkeeper", {"village": [0, 3]}, businesses=["inns"], requires_business=True)]
    for seed in range(50):
        counts = seat_counts(random.Random(seed), roles, "village", 0.5, with_defaults({}), set(), {})
        assert counts["mayor"] == 1 and 4 <= counts["council"] <= 8
        assert "innkeeper" not in counts          # no inn, no innkeeper
        with_inns = seat_counts(random.Random(seed), roles, "village", 0.5, with_defaults({}), set(), {"inns": 2})
        assert with_inns.get("innkeeper", 0) <= 2  # at most one per inn


def test_sliders_make_optional_roles_likelier():
    roles = [role("court-wizard", {"village": [0, 1]}, rules=[{"parameter": "magic", "strength": 3}])]

    def present(magic):
        return sum("court-wizard" in seat_counts(random.Random(seed), roles, "village", 0.5,
                                                 with_defaults({"magic": magic}), set(), {})
                   for seed in range(400))
    assert present(0) < present(50) < present(100)


def test_the_profession_and_the_workplace_count_most():
    miller_role = role("miller", professions=["miller"], businesses=["mills"])
    plain = person("expert", 3)
    miller = person("commoner", 1, profession="miller")
    owner = person("commoner", 1, owns={"mills"})
    assert role_score(miller_role, miller, (0, 1)) > role_score(miller_role, plain, (0, 1)) > 0
    assert role_score(miller_role, owner, (0, 1)) > role_score(miller_role, plain, (0, 1))
    assert role_score(miller_role, person("commoner"), (0, 1)) < 0   # nothing fits
    assert role_score(miller_role, miller, (1, 1)) == 0              # role limit reached


def test_qualities():
    council = role("council", qualities=["elder"])
    priest = role("priest", qualities=["devout"])
    assert role_score(council, person("expert", age_group="old"), (0, 1)) > \
        role_score(council, person("expert", age_group="adult"), (0, 1))
    assert role_score(priest, person("expert", deity=True), (0, 1)) > \
        19 * role_score(priest, person("expert", deity=False), (0, 1))


def test_holders_are_drawn_among_the_fitting_and_limited():
    roles = [role("mayor"), role("council", {"village": [5, 5]}, qualities=["elder"])]
    candidates = {i: person("expert" if i < 10 else "commoner", 1 + i % 4, age_group="middle") for i in range(40)}
    seats = assign_holders(random.Random(4), roles, {"mayor": 1, "council": 5}, candidates, "village", [99])
    holders = [holder for _slug, _seat, holder, _v, _p in seats if holder is not None]
    assert len(seats) == 6
    assert all(candidates[h]["class"] == "expert" for h in holders)
    assert max(Counter(holders).values()) <= ROLE_LIMIT["village"]
    council = [h for slug, _s, h, _v, _p in seats if slug == "council" and h is not None]
    assert len(council) == len(set(council))      # one seat per person per role


def test_some_seats_are_vacant_and_a_death_has_a_predecessor():
    roles = [role("council", {"village": [8, 8]})]
    candidates = {i: person("expert", 2) for i in range(40)}
    vacancies = Counter()
    for seed in range(200):
        for _slug, _seat, holder, vacancy, predecessor in assign_holders(
                random.Random(seed), roles, {"council": 8}, candidates, "large-town", [77]):
            vacancies[vacancy] += 1
            assert (vacancy == "died") == (predecessor == 77)
            assert (holder is None) == bool(vacancy)
    assert 0.02 < sum(n for v, n in vacancies.items() if v) / sum(vacancies.values()) < 0.1
    assert vacancies["died"] and vacancies["left"] and vacancies["contested"]


def test_nobody_fitting_leaves_the_seat_open_or_takes_the_best_misfit():
    roles = [role("archmage", npc_classes=["adept"], pc_classes=["wizard"])]
    candidates = {i: person("commoner") for i in range(10)}
    outcomes = Counter(
        vacancy for seed in range(100) for _s, _n, _h, vacancy, _p in
        assign_holders(random.Random(seed), roles, {"archmage": 1}, candidates, "village"))
    assert outcomes["unfilled"] > 20 and outcomes[""] > 20


# Generated settlements ------------------------------------------------------------

@pytest.fixture(scope="module")
def towns(make_town):
    return {
        "thorp": make_town("Rolethorp", 60, 11),
        "village": make_town("Roleham", 700, 12),
        "town": make_town("Roleton", 2500, 13, parameters={"magic": 90, "religiosity": 80}),
    }


pytestmark = pytest.mark.django_db


def test_every_settlement_has_a_head_and_most_seats_are_held(towns):
    heads = {"thorp": "headman", "village": "mayor", "town": "mayor"}
    for key, town in towns.items():
        offices = list(town.offices.select_related("role", "holder"))
        assert offices, key
        assert any(o.role.slug == heads[key] for o in offices), key
        held = [o for o in offices if o.holder_id]
        assert len(held) >= 0.8 * len(offices), key
        for office in held:
            assert office.holder.presence == "resident" and office.holder.character_class_id
        size = town.size_class.lower().replace(" ", "-")
        stops = successor_stops(ROLES)
        for office in offices:
            assert effective_seats(office.role.seats, size, stops.get(office.role.slug)), office.role.slug


def test_role_limits_per_size(towns):
    for key, limit in (("thorp", 3), ("village", 2), ("town", 1)):
        counts = Counter(towns[key].offices.exclude(holder=None).values_list("holder", flat=True))
        assert max(counts.values()) <= limit, key


def test_holders_mostly_fit_their_role(towns):
    fitting = total = 0
    for office in towns["town"].offices.exclude(holder=None).select_related(
            "role", "holder__character_class", "holder__profession", "holder__workplace__business_type"):
        role, holder = office.role, office.holder
        total += 1
        fitting += (holder.character_class.slug in role.npc_classes + role.pc_classes
                    or (holder.profession and holder.profession.slug in role.professions)
                    or (holder.workplace and holder.workplace.business_type.slug in role.businesses))
    assert fitting >= 0.85 * total  # over many towns about 90 %, single ones 87 to 93 %


def test_roles_are_reproducible(towns, make_town):
    town = towns["village"]
    before = sorted(town.offices.values_list("role__slug", "seat", "holder__index", "vacancy"))
    from world.generation import generate_people
    generate_people(town)
    after = sorted(town.offices.values_list("role__slug", "seat", "holder__index", "vacancy"))
    assert before == after


# Pages ---------------------------------------------------------------------------

@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_the_roles_page_shows_holders_and_vacancies(owner_client, towns):
    town = towns["town"]
    response = owner_client.get(reverse("world:role_list", args=[town.pk]))
    html = response.content.decode()

    assert response.status_code == 200
    assert "Mayor" in html and "Government" in html
    holder = town.offices.exclude(holder=None).select_related("holder").first().holder
    assert holder.full_name in html


def test_leading_figures_are_shown_on_the_settlement_page(owner_client, towns):
    town = towns["village"]
    html = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    html = html[html.index("<main"):]  # the page itself, not the side menu
    assert "Leading figures" in html
    mayor = town.offices.get(role__slug="mayor", seat=1)
    assert html.index("Leading figures") < html.index("Character")
    assert (mayor.holder.full_name if mayor.holder else "Vacant") in html


def test_the_leading_figures_box_links_where_they_sit(owner_client, towns):
    town = towns["town"]
    html = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    box = html[html.index("Leading figures"):html.index("All roles of the settlement")]
    leaders = town.offices.filter(role__importance=1).select_related("role")
    # Holy sites have their own box.
    present = set(town.businesses.filter(deity=None).values_list("business_type__slug", flat=True))
    seated = {slug for office in leaders for slug in office.role.businesses if slug in present}
    assert seated, "a town's leading figures work somewhere"
    assert "Where they sit" in box
    for slug in seated:
        assert f"?type={slug}" in box
    # Every row has the same shape: the role, then two lines for the holder.
    assert box.count('<td><span class="line">') == leaders.count()


def test_the_person_page_lists_their_roles(owner_client, towns):
    office = towns["village"].offices.exclude(holder=None).select_related("role", "holder").first()
    html = owner_client.get(reverse("world:person_detail", args=[towns["village"].pk, office.holder.number])
                            ).content.decode()
    assert office.role.name in html


def test_a_seat_can_be_edited_and_regenerating_asks_first(owner_client, towns):
    town = towns["village"]
    office = town.offices.exclude(holder=None).first()
    other = town.people.exclude(pk=office.holder_id).first()
    url = reverse("world:office_edit", args=[town.pk, office.pk])

    assert owner_client.get(url).status_code == 200
    response = owner_client.post(url, {"holder": other.pk, "vacancy": "contested"})
    office.refresh_from_db()
    assert response.status_code == 302
    assert office.holder == other and office.vacancy == "" and office.edited

    owner_client.post(url, {"holder": "", "vacancy": ""})
    office.refresh_from_db()
    assert office.holder is None and office.vacancy == Vacancy.UNFILLED

    response = owner_client.post(reverse("world:people_generate", args=[town.pk]))
    assert response.status_code == 200 and response.context["edited_offices"] == 1


def test_roles_belong_to_the_owner(member_client, towns):
    town = towns["village"]
    office = town.offices.first()
    assert member_client.get(reverse("world:role_list", args=[town.pk])).status_code == 404
    assert member_client.get(reverse("world:office_edit", args=[town.pk, office.pk])).status_code == 404


def test_the_rules_catalogue_lists_the_roles(member_client, srd_loaded):
    response = member_client.get(reverse("rules:role_list"))
    assert response.status_code == 200 and "Headman" in response.content.decode()
    response = member_client.get(reverse("rules:role_detail", args=["innkeeper"]))
    html = response.content.decode()
    assert response.status_code == 200 and "Inns" in html


def test_a_role_in_use_cannot_be_deleted(towns):
    from rules.usage import settlements_using
    used = Role.objects.get(slug="mayor")
    assert towns["village"] in settlements_using(used)


def test_roles_travel_with_a_settlement_export(owner_client, towns, module_owner):
    town = towns["village"]
    data = owner_client.get(reverse("world:settlement_export", args=[town.pk])).content
    owner_client.post(reverse("world:settlement_import"), {"file": SimpleUploadedFile("t.zip", data)})

    copy = Settlement.objects.filter(owner=module_owner, name=town.name).exclude(pk=town.pk).get()

    def seats(settlement):
        return sorted((o.role.slug, o.seat, o.holder.full_name if o.holder else "", o.vacancy)
                      for o in settlement.offices.select_related("role", "holder"))
    assert seats(copy) == seats(town)
    assert not Office.objects.filter(settlement=copy, holder__settlement=town).exists()
    assert Person.records.filter(settlement=copy).count() == Person.records.filter(settlement=town).count()

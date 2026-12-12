"""Personality types and relationships between inhabitants
(engine/personality.py, engine/relationships.py, world/relationships.py)."""
import random
from collections import Counter

import pytest
from django.urls import reverse

from engine.personality import (
    alignment_fit, choose_personality, compatibility, default_weights, is_code, unusual, validate_personality,
)
from engine.relationships import CAPS, CATEGORIES, Society, band, view
from world.models import Person, Relationship
from world.relationships import ensure_relationships, society

CODES = [a + b + c + d for a in "IE" for b in "SN" for c in "TF" for d in "JP"]
TYPES = [(code, 1, default_weights(code)) for code in CODES]


# Personality -----------------------------------------------------------------------

def test_personality_codes_and_weights():
    assert len(CODES) == 16 and all(is_code(c) for c in CODES)
    assert not is_code("ABCD") and not is_code("IST")
    validate_personality("INTJ", default_weights("INTJ"))
    with pytest.raises(ValueError):
        validate_personality("INTJ", {"lawful": 1})
    with pytest.raises(ValueError):
        validate_personality("XNTJ", default_weights("INTJ"))


def test_personality_follows_alignment_but_not_strictly():
    def judging(alignment):
        rng = random.Random(3)
        return Counter(choose_personality(rng, TYPES, alignment)[3] for _ in range(4000))
    lawful, chaotic, neutral = judging("LN"), judging("CN"), judging("N")
    assert lawful["J"] > 2 * lawful["P"] and chaotic["P"] > 2 * chaotic["J"]
    assert lawful["P"] > 0 and chaotic["J"] > 0
    assert abs(neutral["J"] - neutral["P"]) < 400
    good = Counter(choose_personality(random.Random(4), TYPES, "NG")[2] for _ in range(4000))
    assert good["F"] > good["T"]
    assert alignment_fit(default_weights("ESTP"), "N") == 1
    assert unusual(default_weights("ESTP"), "LG") and not unusual(default_weights("ESFJ"), "LG")


def test_compatibility_favours_alike_types():
    assert compatibility("INTJ", "INTJ") > compatibility("INTJ", "ESFP")
    assert compatibility("INTJ", "ESFP") < 0


# Relationships: the engine -------------------------------------------------------

def person(**fields):
    base = {"adult": True, "alignment": "N", "personality": "ISTJ", "workplace": None, "owns": [],
            "classes": {"commoner": 1}, "mother": None, "father": None, "partner": None}
    return {**base, **fields}


def family_society():
    """Two great-grandparents and their descendants, with partners:

    0 + 1 -> 2, 3;  2 + 10 -> 4, 5;  3 + 11 -> 6;  4 + 12 -> 7;  6 -> 8;
    12's parent 13; 5's partner 14."""
    people = {i: person() for i in range(15)}
    links = {2: (0, 1), 3: (0, 1), 4: (10, 2), 5: (10, 2), 6: (3, 11), 7: (4, 12), 8: (6, None), 12: (13, None)}
    for child, (mother, father) in links.items():
        people[child].update(mother=mother, father=father)
    for a, b in ((0, 1), (2, 10), (3, 11), (4, 12), (5, 14)):
        people[a]["partner"], people[b]["partner"] = b, a
    return Society(9, people)


def test_immediate_and_extended_family():
    found = family_society()
    immediate, extended = found.family_circles(4)
    # Parents, grandparents, sibling, aunt (3), partner, child, nephew (none here).
    assert {2, 10, 0, 1, 5, 3, 12, 7} <= immediate
    # Cousin 6, cousin's child 8, uncle by marriage 11, in-laws 13 and 14.
    assert {6, 8, 11, 13, 14} <= extended
    assert not immediate & extended and 4 not in immediate | extended


def big_society(size=600, seed=5):
    rng = random.Random(seed)
    people = {}
    for index in range(size):
        people[index] = person(
            alignment=rng.choice(["LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"]),
            personality=rng.choice(CODES), workplace=index // 6,
            classes={rng.choice(["commoner", "expert", "warrior"]): rng.randint(1, 4)},
            adult=index % 25 != 0)
    return Society(seed, people)


def test_counts_caps_and_who_takes_part():
    found = big_society()
    totals, categories = Counter(), Counter()
    for index in found.adults[:200]:
        rows = found.relationships(index)
        totals[len(rows)] += 1
        immediate, _extended = found.family_circles(index)
        per = Counter((source, category) for _other, category, source in rows)
        assert all(count <= CAPS[category] for (_source, category), count in per.items())
        assert len({other for other, _c, _s in rows}) == len(rows)
        for other, category, _source in rows:
            assert other != index and found.people[other]["adult"] and other not in immediate
            categories[category] += 1
    assert min(totals) >= 4 and max(totals) <= 12
    # The extremes are rarer than the middle.
    assert categories["close"] < categories["amicable"] and categories["hostile"] < categories["adverse"]
    assert found.relationships(0) == []  # not an adult


def test_two_views_never_cross_from_friend_to_foe():
    found = big_society()
    friendly, hostile = {"close", "amicable"}, {"adverse", "hostile"}
    for index in found.adults[:150]:
        for other, category, _source in found.relationships(index):
            theirs = view(found.seed, other, index, found.people)
            assert theirs is None or (category in friendly) == (theirs in friendly)
            if theirs:
                assert abs(CATEGORIES.index(category) - CATEGORIES.index(theirs)) <= 1
    assert friendly | hostile == set(CATEGORIES)
    assert band(2.5) == "close" and band(0) is None and band(-2.5) == "hostile"


def test_relationships_do_not_depend_on_order():
    found = big_society()
    first = {i: found.relationships(i) for i in found.adults[:40]}
    again = big_society()
    assert {i: again.relationships(i) for i in reversed(again.adults[:40])} == first


# Generated settlements -----------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Friendsby", 250, 31)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


@pytest.mark.django_db
def test_every_inhabitant_has_a_personality(town):
    people = Person.objects.filter(settlement=town)
    assert not people.filter(personality=None).exists()
    assert people.values("personality").distinct().count() >= 12


@pytest.mark.django_db
def test_notable_people_have_relationships_and_others_get_them_later(town):
    related = Person.objects.filter(settlement=town, related=True)
    assert 0 < related.count() < Person.objects.filter(settlement=town).count()
    counts = Counter(Relationship.objects.filter(person__settlement=town).values_list("person_id", flat=True))
    assert counts and all(1 <= n <= 12 for n in counts.values())
    later = Person.objects.filter(settlement=town, related=False).first()
    assert ensure_relationships(later)
    assert later.relationships.count() >= 4
    assert not ensure_relationships(later)  # made once


@pytest.mark.django_db
def test_relationships_made_again_are_the_same(town):
    """Made at generation, or later in another order: the same."""
    def rows(p):
        return sorted((r.other.index, r.category, r.source) for r in p.relationships.select_related("other"))
    people = list(Person.objects.filter(settlement=town, related=True).order_by("index")[:20])
    before = {p.pk: rows(p) for p in people}
    Relationship.objects.filter(person__in=people).delete()
    Person.objects.filter(pk__in=[p.pk for p in people]).update(related=False)
    found = society(town)
    for person in reversed(people):
        person.related = False
        assert ensure_relationships(person, found)
    assert {p.pk: rows(p) for p in people} == before


@pytest.mark.django_db
def test_the_person_page_shows_personality_and_relationships(owner_client, town):
    person = Person.objects.filter(settlement=town, related=True, relationships__isnull=False).first()
    html = owner_client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert person.personality.name in html and "Relationships" in html
    first = person.relationships.select_related("other").first()
    assert first.other.full_name in html and "Sees this person as" in html


@pytest.mark.django_db
def test_the_personality_rules_page(owner_client, srd_loaded):
    html = owner_client.get(reverse("rules:personality_list")).content.decode()
    assert "INTJ" in html and "The Strategist" in html and "Myers" not in html


@pytest.mark.django_db
def test_editing_personality_and_relationships(owner_client, town):
    person = Person.objects.filter(settlement=town, related=True, alignment="LG").first() or \
        Person.objects.filter(settlement=town, related=True).first()
    url = reverse("world:person_edit", args=[town.pk, person.number])
    page = owner_client.get(url)
    data = {}
    for prefix in ("skills", "feats", "equipment", "personal", "relationships"):
        formset = page.context[prefix]
        data.update({f"{prefix}-TOTAL_FORMS": 0 if prefix != "relationships" else 2,
                     f"{prefix}-INITIAL_FORMS": 0, f"{prefix}-MIN_NUM_FORMS": 0,
                     f"{prefix}-MAX_NUM_FORMS": 1000})
        assert formset is not None
    form = page.context["form"]
    for name, field in form.fields.items():
        value = form.initial.get(name, field.initial)
        if value is not None:
            data[name] = getattr(value, "pk", value)
    from rules.models import PersonalityType
    estp = PersonalityType.objects.get(code="ESTP")
    data["personality"] = estp.pk
    data["alignment"] = "LG"
    # A mother (immediate family) and a stranger.
    stranger = Person.objects.filter(settlement=town).exclude(pk=person.pk).exclude(
        pk__in=[person.mother_id or 0, person.father_id or 0, person.partner_id or 0]).last()
    relative = person.partner or Person.objects.filter(settlement=town, mother=person).first()
    rows = [(stranger.number, "hostile")] + ([(relative.number, "close")] if relative else [])
    data["relationships-TOTAL_FORMS"] = len(rows)
    for i, (number, category) in enumerate(rows):
        data[f"relationships-{i}-number"] = number
        data[f"relationships-{i}-category"] = category
    response = owner_client.post(url, data)
    assert response.status_code == 302, response.context and [
        f.errors for f in [response.context["form"]] + list(response.context["relationships"])]
    person.refresh_from_db()
    assert person.personality == estp and person.related
    assert sorted(person.relationships.values_list("other_id", "category")) == sorted(
        [(stranger.pk, "hostile")] + ([(relative.pk, "close")] if relative else []))
    html = owner_client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert "is an unusual personality for someone" in html
    if relative:
        assert "is immediate family" in html


@pytest.mark.django_db
def test_an_unknown_number_is_refused(owner_client, town):
    person = Person.objects.filter(settlement=town, related=True).first()
    url = reverse("world:person_edit", args=[town.pk, person.number])
    page = owner_client.get(url)
    form = page.context["form"]
    data = {name: getattr(form.initial.get(name, field.initial), "pk", form.initial.get(name, field.initial))
            for name, field in form.fields.items() if form.initial.get(name, field.initial) is not None}
    for prefix in ("skills", "feats", "equipment", "personal"):
        data.update({f"{prefix}-TOTAL_FORMS": 0, f"{prefix}-INITIAL_FORMS": 0})
    data.update({"relationships-TOTAL_FORMS": 1, "relationships-INITIAL_FORMS": 0,
                 "relationships-0-number": 99999, "relationships-0-category": "close"})
    response = owner_client.post(url, data)
    assert response.status_code == 200 and "Nobody in this settlement has number 99999" in response.content.decode()


@pytest.mark.django_db
def test_relationships_travel_with_an_export(owner_client, town, module_owner):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from world.models import Settlement
    from world.transfer import import_into, people_csv, read_upload

    people = Person.records.filter(settlement=town)
    data = people_csv(people)
    copy = Settlement.objects.create(owner=module_owner, name="Copyby", population=700, seed=1)
    result = import_into(copy, read_upload(SimpleUploadedFile("people.csv", data if isinstance(data, bytes)
                                                              else data.encode("utf-8"))))
    original = sorted((r.person.index, r.other.index, r.category)
                      for r in Relationship.objects.filter(person__settlement=town).select_related("person", "other"))
    copied = Relationship.objects.filter(person__settlement=copy)
    assert copied.count() == len(original) and result["people"] == people.count()
    assert Person.records.filter(settlement=copy, personality=None).count() == people.filter(personality=None).count()

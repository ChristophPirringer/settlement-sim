"""Hand edits: the character sheet, businesses and generating again."""
import pytest
from django.urls import reverse

from rules.models import CharacterClass, Race
from world.generation import generate_people
from world.models import Business, Person, Settlement
from world.sheet import recompute, sheet_warnings

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    """Built once for this file (conftest.make_town)."""
    return make_town("Quillford", 900, 4, parameters={"magic": 100, "religiosity": 80})


@pytest.fixture
def owner(town):
    return town.owner


@pytest.fixture
def owner_client(client, owner):
    client.force_login(owner)
    return client


def sheet_data(person, **changes):
    """The sheet form as the browser sends it back unchanged, plus changes."""
    data = {
        "given_name": person.given_name, "family_name": person.family_name,
        "sex": person.sex, "age": person.age, "race": person.race_id,
        "character_class": person.character_class_id, "level": person.level,
        "alignment": person.alignment, "deity": person.deity_id or "",
        "profession": person.profession_id or "", "workplace": person.workplace_id or "",
        "marital_status": person.marital_status, "hit_points": person.hit_points,
        "wealth_gp": person.wealth_gp,
        **{f"{a}_score": getattr(person, f"{a}_score") for a in ("str", "dex", "con", "int", "wis", "cha")},
    }
    skills = list((person.skills or {}).items())
    data.update({"skills-TOTAL_FORMS": len(skills), "skills-INITIAL_FORMS": len(skills),
                 "skills-MIN_NUM_FORMS": 0, "skills-MAX_NUM_FORMS": 1000})
    for i, (name, ranks) in enumerate(skills):
        data[f"skills-{i}-name"], data[f"skills-{i}-ranks"] = name, ranks
    feats = person.feats or []
    data.update({"feats-TOTAL_FORMS": len(feats), "feats-INITIAL_FORMS": len(feats),
                 "feats-MIN_NUM_FORMS": 0, "feats-MAX_NUM_FORMS": 1000})
    for i, feat in enumerate(feats):
        data[f"feats-{i}-feat"] = feat["slug"]
        data[f"feats-{i}-choice"] = feat.get("choice") or ""
        data[f"feats-{i}-source"] = feat["source"]
        data[f"feats-{i}-level"] = feat.get("level") or ""
    equipment = person.equipment or []
    data.update({"equipment-TOTAL_FORMS": len(equipment), "equipment-INITIAL_FORMS": len(equipment),
                 "equipment-MIN_NUM_FORMS": 0, "equipment-MAX_NUM_FORMS": 1000})
    for i, entry in enumerate(equipment):
        data[f"equipment-{i}-item"] = entry["slug"]
        data[f"equipment-{i}-count"] = entry.get("count", 1)
        if entry.get("masterwork"):
            data[f"equipment-{i}-masterwork"] = "on"
    personal = person.personal_items or []
    data.update({"personal-TOTAL_FORMS": len(personal), "personal-INITIAL_FORMS": len(personal),
                 "personal-MIN_NUM_FORMS": 0, "personal-MAX_NUM_FORMS": 1000})
    for i, entry in enumerate(personal):
        data[f"personal-{i}-item"] = entry["slug"]
        data[f"personal-{i}-detail"] = entry.get("detail", "")
    magic = person.spellcasting or {}
    book = magic.get("known") or magic.get("spellbook") or {}
    data["magic-spells"] = [slug for slugs in book.values() for slug in slugs]
    data["magic-domains"] = magic.get("domains") or []
    data.update(changes)
    return {key: value for key, value in data.items() if value is not None}


def test_only_the_owner_edits(client, django_user_model, town):
    other = django_user_model.objects.create_user(username="x", password="a-long-test-password-1")
    client.force_login(other)
    assert client.get(reverse("world:person_edit", args=[town.pk, 1])).status_code == 404
    business = town.businesses.first()
    assert client.get(reverse("world:business_edit", args=[town.pk, business.pk])).status_code == 404


def test_generated_sheets_follow_the_rules(town):
    for person in town.people.filter(level__lte=3).select_related(
            "character_class", "race", "deity")[:200]:
        assert sheet_warnings(person) == [], (person.number, sheet_warnings(person))


def test_saving_recomputes_and_warns(owner_client, town):
    person = town.people.filter(character_class__slug="commoner").first()
    url = reverse("world:person_edit", args=[town.pk, person.number])
    assert owner_client.get(url).status_code == 200
    fighter = CharacterClass.objects.get(slug="fighter")
    data = sheet_data(person, character_class=fighter.pk, level=4, alignment="CE",
                      **{"feats-TOTAL_FORMS": len(person.feats) + 1,
                         f"feats-{len(person.feats)}-feat": "great-cleave",
                         f"feats-{len(person.feats)}-source": "manual",
                         f"feats-{len(person.feats)}-level": 4})
    response = owner_client.post(url, data)
    assert response.status_code == 302, response.context and response.context["form"].errors
    person.refresh_from_db()
    assert person.edited and person.level == 4 and person.character_class == fighter
    assert {"slug": "great-cleave", "choice": None, "source": "manual", "level": 4} in person.feats
    warnings = sheet_warnings(person)
    assert any("Great Cleave" in w for w in warnings)
    detail = owner_client.get(reverse("world:person_detail", args=[town.pk, person.number]))
    assert "Great Cleave" in detail.content.decode() and "edited by hand" in detail.content.decode()


def test_class_features_follow_the_new_level(owner_client, town):
    person = town.people.filter(character_class__slug="commoner").first()
    barbarian = CharacterClass.objects.get(slug="barbarian")
    url = reverse("world:person_edit", args=[town.pk, person.number])
    owner_client.post(url, sheet_data(person, character_class=barbarian.pk, level=5, alignment="CN"))
    person.refresh_from_db()
    recompute(person)  # class features are worked out, not stored
    names = [feature["name"] for feature in person.class_features]
    assert "Rage 2/day" in names and "Uncanny dodge" in names


def test_spells_and_domains_are_edited(owner_client, town):
    caster = (town.people.filter(character_class__slug__in=["wizard", "sorcerer"])
              .exclude(spellcasting={}).first())
    assert caster is not None
    url = reverse("world:person_edit", args=[town.pk, caster.number])
    response = owner_client.post(url, sheet_data(caster, **{"magic-spells": ["fireball", "light"]}))
    assert response.status_code == 302
    caster.refresh_from_db()
    book = caster.spellcasting.get("known") or caster.spellcasting.get("spellbook")
    assert book == {"0": ["light"], "3": ["fireball"]}  # stored by spell level
    cleric = town.people.filter(character_class__slug="cleric").exclude(spellcasting={}).first()
    if cleric:
        url = reverse("world:person_edit", args=[town.pk, cleric.number])
        owner_client.post(url, sheet_data(cleric, **{"magic-domains": ["sun"]}))
        cleric.refresh_from_db()
        assert cleric.spellcasting["domains"] == ["sun"]
        assert any("domains" in w for w in sheet_warnings(cleric))


def test_the_staff_picker_splits_staff_and_everyone_else(owner_client, town):
    business = town.businesses.filter(owner__isnull=False).first()
    response = owner_client.get(reverse("world:business_edit", args=[town.pk, business.pk]))
    chosen = {row["pk"] for row in response.context["staff_chosen"]}
    available = {row["pk"] for row in response.context["staff_available"]}
    assert chosen == set(business.staff.values_list("pk", flat=True))
    assert not chosen & available
    assert len(chosen | available) == town.people.count()
    html = response.content.decode()
    assert 'data-role="chosen"' in html and "js/dual_list.js" in html
    # Only the staff's inputs are sent; everyone else's are switched off.
    staff_name = 'name="staff"'
    assert html.count(staff_name) == len(chosen | available)
    assert html.count(staff_name + ' value="') - html.count(" disabled>") == len(chosen)
    assert 'data-sort-key="profession"' in html


def test_business_edit_moves_staff(owner_client, town):
    business = town.businesses.filter(owner__isnull=False).first()
    newcomer = town.people.filter(workplace__isnull=True).first()
    url = reverse("world:business_edit", args=[town.pk, business.pk])
    assert owner_client.get(url).status_code == 200
    data = {"business_type": business.business_type_id, "owner": newcomer.pk,
            "deity": business.deity_id or "", "staff": [newcomer.pk]}
    response = owner_client.post(url, data)
    assert response.status_code == 302, response.context and response.context["form"].errors
    business.refresh_from_db()
    assert business.edited and business.owner == newcomer
    assert list(business.staff.all()) == [newcomer]


def test_generating_again_asks_after_hand_edits(owner_client, make_town):
    town = make_town("Littleford", 60, 4)  # small: it is generated again below
    url = reverse("world:people_generate", args=[town.pk])
    Person.objects.filter(pk=town.people.first().pk).update(edited=True)
    Business.objects.filter(pk=town.businesses.first().pk).update(edited=True)
    response = owner_client.post(url)
    assert response.status_code == 200
    assert response.context["edited_people"] == 1 and response.context["edited_businesses"] == 1
    assert town.people.filter(edited=True).exists()  # nothing generated yet
    response = owner_client.post(url, {"confirm": "yes"})
    assert response.status_code == 302
    assert not town.people.filter(edited=True).exists()


def test_skills_show_their_cost_and_half_ranks_add_nothing(owner_client, town):
    warrior = town.people.filter(character_class__slug="warrior", level__gte=2).first()
    warrior.skills = {"Ride": 2, "Diplomacy": 1.5}  # 2 + 3 points
    warrior.int_score = 10
    warrior.save()
    response = owner_client.get(reverse("world:person_detail", args=[town.pk, warrior.number]))
    sheet = response.context["sheet"]
    rows = {row["name"]: row for row in sheet["skills"]}
    assert rows["Ride"]["class_skill"] and rows["Ride"]["cost"] == 2
    assert not rows["Diplomacy"]["class_skill"] and rows["Diplomacy"]["cost"] == 3
    # 1.5 ranks count as 1 in a check.
    assert rows["Diplomacy"]["total"] == 1 + rows["Diplomacy"]["modifier"] + rows["Diplomacy"]["misc"]
    budget = sheet["skill_budget"]
    assert budget["spent"] == 5
    assert budget["available"] == 2 * 4 + 2 * (warrior.level - 1) + (
        warrior.level + 3 if warrior.race.slug == "human" else 0)

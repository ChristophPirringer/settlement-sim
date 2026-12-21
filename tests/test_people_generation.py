from collections import Counter

import pytest
from django.urls import reverse

from engine.families import YOUNG
from engine.people import ADULT, MIDDLE, OLD, SEXES, VENERABLE, age_ranges
from rules.models import BusinessType, CharacterClass, Race
from world.generation import (
    GENERATION_MAX,
    GenerationError,
    generate_people,
    people_status,
)
from world.models import AgeGroup, Business, Person, Relationship, Settlement, Sex
from world.previews import highest_levels, race_counts

pytestmark = pytest.mark.django_db


@pytest.fixture
def town(django_user_model, srd_loaded):
    owner = django_user_model.objects.create_user(
        username="mapmaker", password="a-long-test-password-1")
    settlement = Settlement.objects.create(
        owner=owner, name="Oakford", population=120, seed=5)
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    return settlement


def snapshot(settlement):
    """Everything about the stored people, as a comparable list."""
    return [
        (p.index, p.race.slug, p.sex, p.age_group, p.age)
        for p in settlement.people.select_related("race")
    ]


def test_one_person_is_generated_per_inhabitant(town):
    assert generate_people(town) == 120

    assert list(town.people.values_list("index", flat=True)) == list(range(120))


def test_race_counts_match_the_race_preview(town):
    generate_people(town)

    expected, _ = race_counts(town)
    generated = Counter(p.race.slug for p in town.people.select_related("race"))
    assert generated == Counter({slug: count for slug, count in expected.items() if count})


def test_every_age_is_inside_the_range_of_its_group(town):
    generate_people(town)

    for person in town.people.select_related("race"):
        race = person.race
        ranges = age_ranges(
            race.adulthood_age, race.middle_age, race.old_age, race.venerable_age)
        low, high = ranges[person.age_group]
        assert low <= person.age <= high


# Everything generation decides about a person (and every light record).
REPEATABLE_FIELDS = (
    "index", "presence", "race__slug", "sex", "age_group", "age", "died_years_ago",
    "given_name", "family_name", "birth_family_name", "character_class__slug", "level",
    "str_score", "dex_score", "con_score", "int_score", "wis_score", "cha_score",
    "hit_points", "marital_status", "partner__index", "mother__index", "father__index",
    "deity__slug", "alignment", "profession__slug", "workplace__business_type__slug",
    "workplace__number", "skills", "feats", "class_features", "spellcasting",
)


def test_generation_is_repeatable(town):
    """The one repeatability test: the same inputs give the same people in
    every detail, light records included."""
    town.parameters = {"magic": 100, "religiosity": 80}
    town.save()

    def everything():
        return list(Person.records.filter(settlement=town).order_by("index")
                    .values_list(*REPEATABLE_FIELDS))

    generate_people(town)
    first = everything()
    generate_people(town)

    assert everything() == first
    assert any(row[-1] for row in first)  # some spellcasters were compared


def test_generating_again_replaces_the_people(town):
    generate_people(town)
    generate_people(town)

    assert town.people.count() == 120


def test_settlements_above_the_limit_are_refused(town):
    town.population = GENERATION_MAX + 1
    town.save()

    with pytest.raises(GenerationError):
        generate_people(town)

    assert town.people.count() == 0


def test_a_dominant_race_is_required(town):
    town.dominant_races.clear()

    with pytest.raises(GenerationError):
        generate_people(town)

    assert town.people.count() == 0


def test_status_follows_the_inputs(town):
    assert people_status(town, town.people.count()) == "none"

    generate_people(town)
    assert people_status(town, town.people.count()) == "current"

    town.seed += 1
    town.save()
    assert people_status(town, town.people.count()) == "outdated"

    generate_people(town)
    assert people_status(town, town.people.count()) == "current"


def test_renaming_does_not_make_the_people_outdated(town):
    generate_people(town)

    town.name = "Oakford Reborn"
    town.save()

    assert people_status(town, town.people.count()) == "current"


def test_model_choices_match_the_engine():
    assert set(AgeGroup.values) == {YOUNG, ADULT, MIDDLE, OLD, VENERABLE}
    assert set(Sex.values) == set(SEXES)


def test_deleting_a_settlement_deletes_its_people(town):
    generate_people(town)

    town.delete()

    assert Person.objects.count() == 0


@pytest.mark.parametrize("way", ["settlement", "owner"])
def test_a_large_city_can_be_deleted(town, way, admin_client, django_user_model):
    """More people than SQLite takes values in one query (32,766)."""
    neighbour = django_user_model.objects.create_user(username="neighbour", password="a-long-test-password-2")
    other = Settlement.objects.create(owner=neighbour, name="Other", population=100, seed=3)
    race, trade = Race.objects.first(), BusinessType.objects.first()
    for place, count in ((town, 40_000), (other, 10)):
        Person.records.bulk_create([Person(
            settlement=place, index=i, race=race, sex=Sex.MALE, age_group=AgeGroup.ADULT, age=30, given_name="A")
            for i in range(count)], batch_size=2000)
        first, second = place.people.order_by("index")[:2]
        Person.records.filter(settlement=place).exclude(pk=first.pk).update(mother=first)
        Person.records.filter(pk=first.pk).update(partner=second)
        Relationship.objects.create(person=first, other=second, category="close", source="work")
        Business.objects.create(settlement=place, business_type=trade, number=1, owner=first)
    if way == "settlement":
        town.delete()
    else:
        response = admin_client.post(reverse("admin:auth_user_changelist"), {
            "action": "delete_selected", "_selected_action": [town.owner_id], "post": "yes"})
        assert response.status_code == 302 and not django_user_model.objects.filter(username="mapmaker").exists()
    assert list(Settlement.objects.all()) == [other]
    assert Person.records.count() == Person.records.filter(settlement=other).count() == 10
    assert Person.records.filter(mother=None).count() == 1 and Person.records.exclude(partner=None).count() == 1
    assert Business.objects.get().owner_id and Relationship.objects.count() == 1

def test_every_person_gets_a_name(town):
    generate_people(town)

    for person in town.people.all():
        assert person.given_name
        assert person.family_name
        assert person.full_name == f"{person.given_name} {person.family_name}"


def test_a_new_generation_version_marks_people_as_outdated(town, monkeypatch):
    generate_people(town)
    assert people_status(town, town.people.count()) == "current"

    monkeypatch.setattr("world.generation.GENERATION_VERSION", 99)

    assert people_status(town, town.people.count()) == "outdated"


def test_a_broken_blend_is_reported_instead_of_crashing(town):
    half_elf = Race.objects.get(slug="half-elf")
    half_elf.naming = {"blend": {"nobody": 1}}
    half_elf.save()
    town.dominant_races.set([half_elf])

    with pytest.raises(GenerationError):
        generate_people(town)

    assert town.people.count() == 0

def test_every_person_gets_a_class_and_a_valid_level(town):
    generate_people(town)
    tops = highest_levels(town)

    for person in town.people.select_related("character_class"):
        assert person.character_class is not None
        assert 1 <= person.level <= tops[person.character_class.slug]


def test_classes_and_levels_are_repeatable(town):
    generate_people(town)
    first = list(town.people.values_list("character_class__slug", "level"))

    generate_people(town)

    assert list(town.people.values_list("character_class__slug", "level")) == first


def test_most_people_are_commoners(town):
    generate_people(town)

    commoners = town.people.filter(character_class__slug="commoner").count()

    assert commoners / town.people.count() > 0.8


def test_militarized_settlements_have_more_warriors(town):
    def warriors(militarization):
        settlement = Settlement.objects.create(
            owner=town.owner, name=f"Fort {militarization}", population=400, seed=5,
            parameters={"militarization": militarization})
        settlement.dominant_races.set(town.dominant_races.all())
        generate_people(settlement)
        return settlement.people.filter(character_class__slug="warrior").count()

    assert warriors(100) > warriors(0)


def test_levels_stay_within_each_class_highest_level_in_a_large_town(town):
    town.population = 3000  # a large town: modifier +3
    town.save()

    generate_people(town)

    tops = highest_levels(town)
    for slug, level in town.people.values_list("character_class__slug", "level"):
        assert level <= tops[slug]
    assert max(town.people.values_list("level", flat=True)) >= 2


def test_a_class_with_no_highest_level_has_no_members(town):
    town.population = 60  # a thorp: paladins and rangers (1d3 - 3) never appear
    town.save()

    generate_people(town)

    tops = highest_levels(town)
    assert tops["paladin"] <= 0 and tops["ranger"] <= 0
    assert not town.people.filter(character_class__slug__in=["paladin", "ranger"]).exists()


def test_a_race_with_a_class_affinity_produces_more_of_that_class(town):
    fightkin = Race.objects.create(
        name="Fightkin", slug="fightkin",
        source=Race.objects.get(slug="human").source,
        class_affinity={"fighter": 1000},
    )
    town.population = 200
    town.parameters = {"homogeneity": 100}
    town.save()
    town.dominant_races.set([fightkin])

    generate_people(town)

    fighters = town.people.filter(character_class__slug="fighter").count()
    assert fighters > 60  # about 45% of 196 people, against well under 1% otherwise


def test_generation_needs_classes(town):
    CharacterClass.objects.all().delete()

    with pytest.raises(GenerationError):
        generate_people(town)

    assert town.people.count() == 0
"""People and businesses saved under the user's account (world/library.py)."""
import pytest
from django.urls import reverse

from world import library
from world.generation import generate_people
from world.models import Business, Person, SavedEntry, Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Oldtown", 600, 5)


@pytest.fixture(scope="module")
def other(make_town):
    return make_town("Newtown", 300, 9)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def url(name, town, *args):
    return reverse(f"world:{name}", args=[town.pk, *args])


def classed(town):
    return town.people.filter(character_class__isnull=False).order_by("index").first()


def staffed(town):
    return next(b for b in town.businesses.order_by("pk") if b.staff.count() > 1 and b.owner_id)


def test_a_person_is_saved_once_and_added_elsewhere(owner_client, town, other):
    person = classed(town)
    assert "Save to my account" in owner_client.get(url("person_detail", town, person.number)).content.decode()
    for _twice in range(2):
        response = owner_client.post(url("person_save", town, person.number))
        assert response.url == url("person_detail", town, person.number)
    entry = SavedEntry.objects.get()
    assert (entry.name, entry.origin) == (person.full_name, "Oldtown")
    before = other.people.count()
    response = owner_client.post(reverse("world:library_import"), {"settlement": other.pk, "entry": entry.pk})
    assert other.people.count() == before + 1
    copy = Person.records.filter(settlement=other).order_by("-index").first()
    assert response.url == url("person_detail", other, copy.number)
    assert (copy.full_name, copy.level, copy.str_score, copy.feats) == (
        person.full_name, person.level, person.str_score, person.feats)


def test_the_button_saves_and_removes(owner_client, town):
    for page, address in ((url("person_detail", town, classed(town).number), url("person_save", town, classed(town).number)),
                          (url("business_detail", town, staffed(town).pk), url("business_save", town, staffed(town).pk))):
        assert "Remove from my account" not in owner_client.get(page).content.decode()
        owner_client.post(address, {"on": "1"})
        text = owner_client.get(page).content.decode()
        assert "Remove from my account" in text and "Save to my account" not in text
        owner_client.post(address, {"on": "0"})
        assert "Save to my account" in owner_client.get(page).content.decode()
        assert not SavedEntry.objects.exists()


def test_the_button_knows_them_after_edits_and_generating_again(owner_client, town):
    person = classed(town)
    page = url("person_detail", town, person.number)
    owner_client.post(url("person_save", town, person.number))
    Person.records.filter(pk=person.pk).update(wealth_gp=99999, given_name="Ulfgar")
    assert "Remove from my account" in owner_client.get(page).content.decode()
    Person.records.filter(pk=person.pk).update(given_name=person.given_name)
    generate_people(town)
    assert "Remove from my account" in owner_client.get(page).content.decode()
    # Someone else under the same number: not saved, and the copy stays.
    town.seed += 1
    town.save()
    generate_people(town)
    assert "Remove from my account" not in owner_client.get(page).content.decode()
    owner_client.post(url("person_save", town, person.number), {"on": "0"})
    assert SavedEntry.objects.get().name == person.full_name


def test_a_copy_without_a_source_is_linked_not_doubled(town):
    entry = library.save_person(classed(town))
    SavedEntry.objects.update(settlement=None, key="", trace="")
    assert library.save_person(classed(town)).pk == entry.pk
    assert SavedEntry.objects.get().settlement == town


def test_a_business_brings_its_people_and_stock(owner_client, town, other):
    business = staffed(town)
    people = set(business.staff.values_list("pk", flat=True)) | {business.owner_id}
    assert "Save to my account" in owner_client.get(url("business_detail", town, business.pk)).content.decode()
    for _twice in range(2):  # the same although a ZIP carries the time
        owner_client.post(url("business_save", town, business.pk))
    entry = SavedEntry.objects.get()
    assert entry.people == len(people)
    response = owner_client.post(reverse("world:library_import"), {"settlement": other.pk, "entry": entry.pk})
    copy = Business.objects.filter(settlement=other).order_by("-pk").first()
    assert response.url == url("business_detail", other, copy.pk)
    assert copy.name == business.name and copy.owner.full_name == business.owner.full_name
    assert copy.staff.count() == business.staff.count() and copy.stock.count() == business.stock.count()


def test_the_copy_outlives_its_settlement(owner_client, module_owner, town, other):
    library.save_person(classed(town))
    library.save_business(staffed(town))
    Settlement.objects.filter(pk=town.pk).first().delete()
    page = owner_client.get(reverse("world:library")).content.decode()
    assert page.count('name="entry"') == 2 and "Oldtown" in page and "Newtown" in page
    ids = list(SavedEntry.objects.values_list("pk", flat=True))
    response = owner_client.post(reverse("world:library_import"), {"settlement": other.pk, "entry": ids}, follow=True)
    assert "Imported" in response.content.decode()


def test_the_import_boxes_offer_what_fits(owner_client, module_owner, town, other):
    assert "From your account" not in owner_client.get(url("person_list", other)).content.decode()
    person = library.save_person(classed(town))
    business = library.save_business(staffed(town))
    option = '<option value="{}">'.format
    people = owner_client.get(url("person_list", other)).content.decode()
    assert option(person.pk) in people and option(business.pk) not in people
    businesses = owner_client.get(url("business_list", other)).content.decode()
    assert option(business.pk) in businesses and option(person.pk) not in businesses
    both = owner_client.get(url("settlement_detail", other)).content.decode()
    assert option(person.pk) in both and option(business.pk) in both


def test_files_and_deleting(owner_client, module_owner, town):
    person = library.save_person(classed(town))
    business = library.save_business(staffed(town))
    response = owner_client.get(reverse("world:library_file", args=[person.pk]))
    assert response.content.startswith(b"\xef\xbb\xbfkey,") and ".csv" in response["Content-Disposition"]
    assert owner_client.get(reverse("world:library_file", args=[business.pk])).content.startswith(b"PK")
    address = reverse("world:library_delete", args=[person.pk])
    owner_client.get(address)
    assert SavedEntry.objects.count() == 2
    owner_client.post(address)
    assert SavedEntry.objects.get() == business


def test_everyone_has_their_own(member_client, module_owner, town, other, django_user_model):
    entry = library.save_person(classed(town))
    for name in ("library_file", "library_delete"):
        assert member_client.get(reverse(f"world:{name}", args=[entry.pk])).status_code == 404
    assert entry.name not in member_client.get(reverse("world:library")).content.decode()
    assert member_client.post(url("person_save", town, 1)).status_code == 404
    assert member_client.post(url("business_save", town, town.businesses.first().pk)).status_code == 404
    import_url = reverse("world:library_import")
    assert member_client.post(import_url, {"settlement": other.pk, "entry": entry.pk}).status_code == 404
    mine = Settlement.objects.create(owner=django_user_model.objects.get(username="member"), name="Mine", population=50)
    member_client.post(import_url, {"settlement": mine.pk, "entry": entry.pk})
    assert not Person.records.filter(settlement=mine).exists()


def test_wrong_choices_and_a_settlement_without_people(owner_client, module_owner, town):
    entry = library.save_person(classed(town))
    import_url = reverse("world:library_import")
    for data in ({}, {"settlement": "x", "entry": entry.pk}, {"settlement": town.pk}, {"settlement": town.pk, "entry": "²"}):
        assert owner_client.post(import_url, data).url == reverse("world:library")
    empty = Settlement.objects.create(owner=module_owner, name="Empty", population=50)
    page = owner_client.post(import_url, {"settlement": empty.pk, "entry": entry.pk}, follow=True).content.decode()
    assert "have not been generated yet" in page


def test_an_account_holds_only_so_many(owner_client, module_owner, town, monkeypatch):
    monkeypatch.setattr(library, "SAVED_MOST", 0)
    owner_client.post(url("person_save", town, classed(town).number))
    assert not SavedEntry.objects.exists()

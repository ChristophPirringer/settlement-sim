"""Bookmarks and notes (world/marks.py, world/mark_views.py)."""
from datetime import UTC, datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from world.generation import generate_people
from world.marks import business_mark_key, mark_rows, save_note, set_bookmark
from world.models import NOTE_LENGTH, Bookmark, Note, Person, Settlement
from world.townmap import ensure_map
from world.transfer import import_settlement, read_upload, settlement_zip

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Markham", 1500, 11)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def person_of(town):
    return town.people.order_by("index").first()


def business_of(town):
    return town.businesses.select_related("business_type").order_by("pk").first()


def url(name, town, *args):
    return reverse(f"world:{name}", args=[town.pk, *args])


def targets(town):
    """One (kind, key) of every kind of target."""
    data = ensure_map(town)
    assert data["lots"]
    return [("person", str(person_of(town).number)), ("business", business_mark_key(business_of(town))),
            ("district", str(town.districts.first().number)), ("building", "0"), ("place", "0")]


def change_everyone(town):
    """Another seed: other people, districts and map under the same numbers."""
    town.seed += 1
    town.save()
    generate_people(town)


# The pages ---------------------------------------------------------------------------

def test_every_kind_can_be_bookmarked_and_is_listed(owner_client, town):
    for kind, key in targets(town):
        response = owner_client.post(url("bookmark_set", town), {"kind": kind, "key": key, "on": "1"})
        assert response.status_code == 302, kind
        assert owner_client.get(response.url).status_code == 200
    assert Bookmark.objects.filter(settlement=town).count() == 5
    page = owner_client.get(url("mark_list", town))
    assert [len(rows) for _title, rows in page.context["bookmarks"]] == [1] * 5
    assert not page.context["lost"]
    assert person_of(town).full_name in page.content.decode()
    assert "(5)" in owner_client.get(url("settlement_detail", town)).content.decode()


def test_the_button_on_a_page_adds_and_removes(owner_client, town):
    person = person_of(town)
    page = url("person_detail", town, person.number)
    assert not owner_client.get(page).context["bookmark"]["on"]
    for _twice in range(2):  # pressed twice: still one bookmark
        owner_client.post(url("bookmark_set", town), {"kind": "person", "key": str(person.number), "on": "1"})
    assert Bookmark.objects.filter(settlement=town).count() == 1
    assert owner_client.get(page).context["bookmark"]["on"]
    owner_client.post(url("bookmark_set", town), {"kind": "person", "key": str(person.number), "on": "0"})
    assert not Bookmark.objects.filter(settlement=town).exists()


@pytest.mark.parametrize("kind, key", [
    ("person", "9999999"), ("person", "x"), ("person", "²"), ("person", ""), ("person", "9" * 40), ("business", "bakers"),
    ("business", "none#1"), ("district", "0"), ("building", "9999999"), ("place", "-1"), ("dragon", "1")])
def test_what_does_not_exist_cannot_be_bookmarked(owner_client, town, kind, key):
    response = owner_client.post(url("bookmark_set", town), {"kind": kind, "key": key, "on": "1"})
    assert response.status_code == 404
    assert not Bookmark.objects.exists()


def test_the_map_bookmarks_buildings_businesses_and_places(owner_client, town):
    page = owner_client.get(url("town_map", town))
    assert page.context["places"][0]["mark"] == {"kind": "place", "key": "0", "on": False}
    homes = town.__class__.objects.get(pk=town.pk).homes_data["lots"]
    shop = next(int(i) for i, home in homes.items() if home["b"])
    house = next(int(i) for i, home in homes.items() if home["h"] and not home["b"])
    assert owner_client.get(url("map_building", town, house)).json()["mark"] == {
        "kind": "building", "key": str(house), "on": False}
    mark = owner_client.get(url("map_building", town, shop)).json()["mark"]
    assert mark["kind"] == "business"
    answer = owner_client.post(url("bookmark_set", town), {**mark, "on": "1"}, headers={"X-Bookmark": "1"})
    assert answer.json() == {"on": True}
    assert owner_client.get(url("map_building", town, shop)).json()["mark"]["on"]


def test_a_note_is_written_and_shown(owner_client, town):
    person = person_of(town)
    save, page = url("note_save", town), url("person_detail", town, person.number)
    on = {"kind": "person", "key": str(person.number)}
    owner_client.post(save, {**on, "text": " Owes 50 gp.\r\n<script>alert(1)</script> "})
    assert Note.objects.get().text == "Owes 50 gp.\n<script>alert(1)</script>"
    for address in (page, url("mark_list", town)):
        html = owner_client.get(address).content.decode()
        assert "Owes 50 gp." in html and "<script>alert(1)" not in html
    for bad in ("x" * (NOTE_LENGTH + 1), "  "):
        assert owner_client.post(save, {**on, "text": bad}).status_code == 302
    assert Note.objects.get().text.startswith("Owes")
    assert owner_client.post(save, {"kind": "person", "key": "9999999", "text": "x"}).status_code == 404
    assert owner_client.post(save, {"kind": "district", "key": "1", "text": "x"}).status_code == 404


def test_a_note_is_edited_and_deleted(owner_client, town):
    number = str(person_of(town).number)
    save_note(town, "person", number, "Old")
    note, page = Note.objects.get(), url("person_detail", town, number)
    edit, delete = url("note_edit", town, note.pk), url("note_delete", town, note.pk)
    html = owner_client.get(page).content.decode()
    assert edit in html and delete in html and "Write a note" not in html
    assert "All bookmarks and notes" not in html
    # The day and time of writing stay until changed; times are the browser's.
    owner_client.cookies["timezone"] = "Europe/Vienna"
    owner_client.post(edit, {"text": "a\r\nb" + "x" * (NOTE_LENGTH - 3), "created_at": "2026-07-01T14:30"})
    note.refresh_from_db()
    assert note.text.startswith("a\nb") and note.created_at == datetime(2026, 7, 1, 12, 30, tzinfo=UTC)
    assert "01 Jul 2026, 14:30" in owner_client.get(page).content.decode()
    assert 'value="2026-07-01T14:30"' in owner_client.get(edit).content.decode()
    assert owner_client.post(edit, {"text": "x", "created_at": "soon"}).status_code == 200
    assert owner_client.post(f"{edit}?back=list", {"text": "x", "created_at": "2026-07-01T14:30"}).url == url(
        "mark_list", town)
    assert "cannot be undone" in owner_client.get(delete).content.decode() and Note.objects.exists()
    assert owner_client.post(delete).url == page
    assert not Note.objects.exists()


def test_a_lost_note_is_edited_and_deleted_from_the_list(owner_client, town):
    note = Note.objects.create(settlement=town, kind="person", key="1", label="Gone", trace="x", lost=True, text="t")
    address = url("note_delete", town, note.pk)
    assert address in owner_client.get(url("mark_list", town)).content.decode()
    assert owner_client.get(url("note_edit", town, note.pk)).status_code == 200
    owner_client.post(address, follow=True)
    assert not Note.objects.exists()


@pytest.mark.parametrize("zone", ["Nowhere/Town", "../../etc/passwd", "", "\x00", "Europe"])
def test_a_broken_time_zone_does_no_harm(owner_client, town, zone):
    # In the raw header, as a browser may send it: Python's cookie jar no
    # longer takes control characters.
    cookies = "; ".join(f"{name}={morsel.value}" for name, morsel in owner_client.cookies.items())
    assert owner_client.get(url("mark_list", town), HTTP_COOKIE=f"{cookies}; timezone={zone}").status_code == 200


def test_a_business_takes_a_note(owner_client, town):
    business = business_of(town)
    page = url("business_detail", town, business.pk)
    assert "Write a note" in owner_client.get(page).content.decode()
    key = business_mark_key(business)
    response = owner_client.post(url("note_save", town), {"kind": "business", "key": key, "text": "Sells poison."})
    assert response.url == page
    generate_people(town)  # the business has a new row, the note stays
    html = owner_client.get(url("business_detail", town, business_of(town).pk)).content.decode()
    assert "Sells poison." in html


def test_the_user_menu_leads_to_all_settlements_marks(owner_client, member_client, town, module_owner):
    number = str(person_of(town).number)
    set_bookmark(town, "person", number, True)
    save_note(town, "person", number, "Across towns")
    owner_client.force_login(module_owner)
    address = reverse("world:all_marks")
    assert f'href="{address}"' in owner_client.get(url("settlement_detail", town)).content.decode()
    html = owner_client.get(address).content.decode()
    assert "Markham" in html and "Across towns" in html
    opened = url("mark_open", town, "bookmark", Bookmark.objects.get().pk)
    assert owner_client.get(opened).url == url("person_detail", town, number)
    Bookmark.objects.update(lost=True)
    assert owner_client.get(opened).url == url("mark_list", town)
    owner_client.force_login(town.owner.__class__.objects.get(username="member"))
    assert "Across towns" not in owner_client.get(address).content.decode()
    assert owner_client.get(opened).status_code == 404


def test_light_records_take_notes_too(owner_client, town):
    child = Person.records.filter(settlement=town, presence="child").first()
    owner_client.post(url("note_save", town), {"kind": "person", "key": str(child.number), "text": "Saw the thief."})
    assert "Saw the thief." in owner_client.get(url("person_detail", town, child.number)).content.decode()


def test_only_the_owner_reaches_them(client, member_client, town):
    number = person_of(town).number
    save_note(town, "person", str(number), "Secret")
    note = Note.objects.get()
    assert member_client.get(url("mark_list", town)).status_code == 404
    for address in (url("note_edit", town, note.pk), url("note_delete", town, note.pk)):
        assert member_client.get(address).status_code == 404
        assert member_client.post(address, {"text": "x", "created_at": "2026-07-01T14:30"}).status_code == 404
    for address in (url("bookmark_set", town), url("note_save", town),
                    url("mark_remove", town, "note", note.pk)):
        assert member_client.post(address, {"kind": "person", "key": str(number), "on": "1", "text": ""}
                                  ).status_code == 404
    assert Note.objects.get().text == "Secret" and not Bookmark.objects.exists()
    client.logout()
    assert client.get(url("mark_list", town)).status_code == 302


def test_adding_and_removing_need_a_post(owner_client, town):
    for address in (url("bookmark_set", town), url("note_save", town), url("mark_remove", town, "note", 1)):
        assert owner_client.get(address).status_code == 405


# Generating again --------------------------------------------------------------------

def test_they_stay_when_the_same_people_are_generated_again(owner_client, town):
    for kind, key in targets(town):
        set_bookmark(town, kind, key, True)
    save_note(town, "person", str(person_of(town).number), "Remember me")
    generate_people(town)
    assert not Bookmark.objects.filter(lost=True).exists() and not Note.objects.filter(lost=True).exists()
    rows = mark_rows(town)
    assert not rows["lost"] and len(rows["notes"]) == 1 and len(rows["bookmarks"]) == 5
    # The business's page has a new address; the list knows it.
    business = next(row for title, found in rows["bookmarks"] for row in found if row["mark"].kind == "business")
    assert owner_client.get(business["target"].url).status_code == 200


def test_a_note_never_lands_on_someone_else_and_comes_back(owner_client, town):
    person = person_of(town)
    number, name = person.number, person.full_name
    save_note(town, "person", str(number), "The real one")
    set_bookmark(town, "building", "0", True)
    change_everyone(town)
    stranger = Person.records.get(settlement=town, index=number - 1)
    assert stranger.full_name != name
    assert "The real one" not in owner_client.get(url("person_detail", town, number)).content.decode()
    rows = mark_rows(town)
    assert {row["mark"].label for row in rows["lost"] if row["is_note"]} == {name}
    assert len(rows["lost"]) == 2 and not rows["bookmarks"]
    html = owner_client.get(url("mark_list", town)).content.decode()
    assert "No longer found" in html and "The real one" in html
    # The stranger can have a note of their own under the same number.
    save_note(town, "person", str(number), "The stranger")
    town.seed -= 1
    town.save()
    generate_people(town)
    ensure_map(town)
    assert Note.objects.get(lost=False).text == "The real one"
    assert Note.objects.get(lost=True).text == "The stranger"
    assert not Bookmark.objects.get().lost


def test_a_lost_one_can_be_removed(owner_client, town):
    save_note(town, "person", str(person_of(town).number), "Gone")
    change_everyone(town)
    note = Note.objects.get()
    assert note.lost
    owner_client.post(url("mark_remove", town, "note", note.pk))
    assert not Note.objects.exists()


def test_a_person_renamed_by_hand_keeps_the_note(owner_client, town):
    person = person_of(town)
    save_note(town, "person", str(person.number), "Same person")
    Person.records.filter(pk=person.pk).update(given_name="Ulfgar", edited=True)
    rows = mark_rows(town)
    assert rows["notes"][0]["target"].label.startswith("Ulfgar")
    # Generating again undoes the new name: listed under the name it had.
    generate_people(town)
    assert mark_rows(town)["lost"][0]["mark"].label.startswith("Ulfgar")


def test_the_confirmation_mentions_them(owner_client, town):
    person = person_of(town)
    Person.records.filter(pk=person.pk).update(edited=True)
    address = url("people_generate", town)
    assert "Your bookmarks and notes are kept" not in owner_client.post(address).content.decode()
    save_note(town, "person", str(person.number), "x")
    assert "Your bookmarks and notes are kept" in owner_client.post(address).content.decode()


# Export and import -------------------------------------------------------------------

def test_a_district_bookmark_alone_travels_too(town, module_owner):
    """The copy's districts are made before its marks are checked."""
    kind, key = targets(town)[2]
    set_bookmark(town, kind, key, True)
    copy, _report = import_settlement(
        module_owner, read_upload(SimpleUploadedFile("town.zip", settlement_zip(town))))
    assert not Bookmark.objects.get(settlement=copy).lost


def test_they_travel_with_the_settlement_zip(town, module_owner):
    for kind, key in targets(town):
        set_bookmark(town, kind, key, True)
    save_note(town, "person", str(person_of(town).number), 'Two lines,\n"quoted", ü')
    Note.objects.create(settlement=town, kind="person", key="1", label="Old one", trace="x", lost=True, text="Was here")
    moment = datetime(2026, 7, 1, 12, 30, tzinfo=UTC)
    Note.objects.update(created_at=moment)
    content = read_upload(SimpleUploadedFile("town.zip", settlement_zip(town)))
    copy, _report = import_settlement(module_owner, content)
    rows = mark_rows(copy)
    assert rows["notes"][0]["mark"].created_at == moment
    assert len(rows["bookmarks"]) == 5
    assert rows["notes"][0]["mark"].text == 'Two lines,\n"quoted", ü'
    assert rows["notes"][0]["target"].label == person_of(town).full_name
    assert [row["mark"].label for row in rows["lost"]] == ["Old one"]


def test_files_without_or_with_broken_marks_import(town, module_owner):
    content = read_upload(SimpleUploadedFile("town.zip", settlement_zip(town)))
    row = {"what": "note", "kind": "person", "key": "999999", "label": "Nobody", "trace": "", "lost": "0", "text": "t",
           "created": "2026-99-99T10:00"}
    content["marks"] = [row, {**row, "what": "spell"}, {**row, "kind": "dragon"}, {**row, "text": None},
                        {**row, "what": "bookmark", "kind": "building", "key": "999999"}]
    copy, _report = import_settlement(module_owner, content)
    assert len(mark_rows(copy)["lost"]) == 2
    del content["marks"]
    copy, _report = import_settlement(module_owner, content)
    assert Settlement.objects.filter(pk=copy.pk).exists() and not copy.bookmarks.exists()

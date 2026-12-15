"""The PDF character sheet and the CSV exports and imports (world/sheet_pdf.py, world/transfer.py)."""
import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from world.models import Business, Person, Settlement
from world.transfer import TransferError, import_into, people_csv, read_upload

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Exportville", 600, 5, parameters={"magic": 80})


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


@pytest.fixture
def blank_template(tmp_path, settings):
    """A two-page stand-in for the (private) WotC sheet, the same page size."""
    path = tmp_path / "sheet.pdf"
    pdf = canvas.Canvas(str(path), pagesize=(702, 891))
    pdf.showPage()
    pdf.showPage()
    pdf.save()
    settings.CHARACTER_SHEET_PDF = path
    return path


def classed(town):
    return town.people.filter(character_class__isnull=False).order_by("index").first()


def upload(name, data):
    return SimpleUploadedFile(name, data if isinstance(data, bytes) else data.encode("utf-8"))


# PDF -------------------------------------------------------------------------

def test_the_sheet_is_filled_in(owner_client, town, blank_template):
    person = classed(town)
    response = owner_client.get(reverse("world:person_sheet_pdf", args=[town.pk, person.number]))

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    reader = PdfReader(io.BytesIO(response.content))
    assert len(reader.pages) == 2
    text = reader.pages[0].extract_text()
    assert person.full_name in text and person.character_class.name in text
    assert town.name in reader.pages[1].extract_text()


def logo_template(path):
    """A sheet with a logo and a caption where the real one has them, and a
    box and a label beside them."""
    pdf = canvas.Canvas(str(path), pagesize=(702, 891))
    pdf.rect(440, 891 - 140, 100, 25, fill=1)     # the logo
    pdf.drawString(430, 891 - 156, "RECORD SHEET")
    pdf.rect(450, 891 - 198, 60, 12)              # below: stays
    pdf.drawString(430, 891 - 176, "NONLETHAL")
    pdf.showPage()
    pdf.drawString(430, 891 - 156, "PAGE TWO")
    pdf.showPage()
    pdf.save()


def test_a_portrait_takes_the_place_of_the_logo(owner_client, town, blank_template):
    logo_template(blank_template)
    person = town.people.filter(character_class__isnull=False, race__slug="human").order_by("index").first()
    url = reverse("world:person_sheet_pdf", args=[town.pk, person.number])

    plain = PdfReader(io.BytesIO(owner_client.get(url).content))
    assert "RECORD SHEET" in plain.pages[0].extract_text() and not plain.pages[0].images

    Person.objects.filter(pk=person.pk).update(has_portrait=True)
    reader = PdfReader(io.BytesIO(owner_client.get(url).content))
    text = reader.pages[0].extract_text()
    assert "RECORD SHEET" not in text and "NONLETHAL" in text and person.full_name in text
    assert "PAGE TWO" in reader.pages[1].extract_text() and not reader.pages[1].images
    [picture] = reader.pages[0].images
    assert "/SMask" in picture.indirect_reference.get_object()  # see-through background
    drawn = reader.pages[0].get_contents().get_data()
    assert drawn.count(b" re") == plain.pages[0].get_contents().get_data().count(b" re") - 1  # only the logo's


def test_a_missing_template_says_where_it_belongs(owner_client, town, settings, tmp_path):
    settings.CHARACTER_SHEET_PDF = tmp_path / "nowhere.pdf"
    person = classed(town)
    response = owner_client.get(reverse("world:person_sheet_pdf", args=[town.pk, person.number]))

    assert response.status_code == 503
    assert "nowhere.pdf" in response.content.decode()


def test_only_the_owner_gets_the_sheet(member_client, town, blank_template):
    person = classed(town)
    response = member_client.get(reverse("world:person_sheet_pdf", args=[town.pk, person.number]))

    assert response.status_code == 404


# CSV -------------------------------------------------------------------------

def other_town(owner, name="Elsewhere"):
    return Settlement.objects.create(owner=owner, name=name, population=50, seed=9)


def test_a_person_moves_to_another_settlement(owner_client, town, module_owner):
    person = classed(town)
    data = owner_client.get(reverse("world:person_export", args=[town.pk, person.number])).content
    target = other_town(module_owner)

    response = owner_client.post(reverse("world:import_into_settlement", args=[target.pk]),
                                 {"file": upload("person.csv", data)})

    assert response.status_code == 302
    moved = target.people.get()
    assert (moved.full_name, moved.race, moved.character_class, moved.level) == (
        person.full_name, person.race, person.character_class, person.level)
    assert (moved.skills, moved.feats, moved.equipment, moved.languages) == (
        person.skills, person.feats, person.equipment, person.languages)
    assert moved.hit_points == person.hit_points and moved.str_score == person.str_score
    assert moved.edited and moved.index == 0
    assert moved.partner is None and moved.workplace is None


def test_imported_people_get_numbers_after_the_existing_ones(town, module_owner):
    content = read_upload(upload("people.csv", people_csv(town.people.filter(index__lt=3))))
    target = other_town(module_owner)
    import_into(target, content)
    report = import_into(target, content)

    assert report["people"] == 3
    assert sorted(target.people.values_list("index", flat=True)) == list(range(6))


def test_a_business_comes_with_its_owner_and_staff(owner_client, town, module_owner):
    business = Business.objects.filter(settlement=town, owner__isnull=False, staff__isnull=False).first()
    data = owner_client.get(reverse("world:business_export", args=[town.pk, business.pk])).content
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert sorted(names) == ["businesses.csv", "people.csv", "stock.csv"]
    target = other_town(module_owner)

    owner_client.post(reverse("world:import_into_settlement", args=[target.pk]),
                      {"file": upload("business.zip", data)})

    copy = target.businesses.get()
    assert copy.business_type == business.business_type and copy.number == 1
    assert copy.owner.full_name == business.owner.full_name
    assert copy.staff.count() == business.staff.count()
    assert target.people.filter(workplace=copy).count() >= business.staff.count()


def test_a_whole_settlement_round_trips(owner_client, town, module_owner):
    data = owner_client.get(reverse("world:settlement_export", args=[town.pk])).content

    response = owner_client.post(reverse("world:settlement_import"), {"file": upload("town.zip", data)})

    copy = Settlement.objects.filter(owner=module_owner, name=town.name).exclude(pk=town.pk).get()
    assert response.status_code == 302 and response["Location"].endswith(f"/{copy.pk}/")
    assert Person.records.filter(settlement=copy).count() == Person.records.filter(settlement=town).count()
    assert copy.businesses.count() == town.businesses.count()
    assert set(copy.dominant_races.all()) == set(town.dominant_races.all())
    assert (copy.population, copy.seed, copy.parameters) == (town.population, town.seed, town.parameters)
    couples = town.people.filter(partner__isnull=False).count()
    assert copy.people.filter(partner__isnull=False).count() == couples
    assert not copy.people.filter(edited=True).exists()


def test_the_people_export_follows_the_list_filters(owner_client, town):
    url = reverse("world:people_export", args=[town.pk])
    everyone = owner_client.get(url).content.decode().count("\n")
    warriors = owner_client.get(url, {"class": "warrior"}).content.decode().count("\n")

    assert 1 < warriors < everyone


def test_exports_and_imports_belong_to_the_owner(member_client, town):
    person = classed(town)
    assert member_client.get(reverse("world:person_export", args=[town.pk, person.number])).status_code == 404
    assert member_client.get(reverse("world:settlement_export", args=[town.pk])).status_code == 404
    response = member_client.post(reverse("world:import_into_settlement", args=[town.pk]),
                                  {"file": upload("x.csv", "a,b\n")})
    assert response.status_code == 404


@pytest.mark.parametrize("name, data", [
    ("notes.csv", "name,colour\nAnna,blue\n"),
    ("broken.zip", b"PK\x03\x04 not really a zip"),
    ("empty.zip", b""),
])
def test_bad_uploads_are_refused(name, data):
    with pytest.raises(TransferError):
        read_upload(upload(name, data))


def test_a_settlement_import_needs_a_settlement_file(owner_client, town):
    data = people_csv(town.people.filter(index__lt=2))
    response = owner_client.post(reverse("world:settlement_import"), {"file": upload("p.csv", data)},
                                 follow=True)

    assert "no settlement" in response.content.decode()


def test_the_people_page_takes_only_people_and_the_business_page_only_businesses(
        owner_client, town, module_owner):
    person = classed(town)
    people = owner_client.get(reverse("world:person_export", args=[town.pk, person.number])).content
    business = Business.objects.filter(settlement=town, owner__isnull=False).first()
    shop = owner_client.get(reverse("world:business_export", args=[town.pk, business.pk])).content
    target = other_town(module_owner)
    url = reverse("world:import_into_settlement", args=[target.pk])

    response = owner_client.post(url, {"kind": "people", "file": upload("b.zip", shop)})
    assert response.url == reverse("world:person_list", args=[target.pk])
    response = owner_client.post(url, {"kind": "businesses", "file": upload("p.csv", people)})
    assert response.url == reverse("world:business_list", args=[target.pk])
    assert not target.businesses.exists() and not target.people.exists()

    owner_client.post(url, {"kind": "people", "file": upload("p.csv", people)})
    owner_client.post(url, {"kind": "businesses", "file": upload("b.zip", shop)})
    assert target.people.exists() and target.businesses.count() == 1

    html = owner_client.get(reverse("world:person_list", args=[target.pk])).content.decode()
    assert 'name="kind" value="people"' in html and 'accept=".csv"' in html
    html = owner_client.get(reverse("world:business_list", args=[target.pk])).content.decode()
    assert 'name="kind" value="businesses"' in html and 'accept=".zip"' in html


def test_a_class_path_travels_with_the_person(town, module_owner):
    person = classed(town)
    person.class_levels = [{"class": "fighter", "levels": 3}, {"class": "rogue", "levels": 2}]
    person.save()
    content = read_upload(upload("people.csv", people_csv(town.people.filter(pk=person.pk))))
    target = other_town(module_owner)
    import_into(target, content)

    copy = target.people.get()
    assert copy.class_levels == person.class_levels
    assert copy.character_class.slug == "fighter" and copy.level == 5 and copy.is_multiclass


def test_old_files_without_class_paths_still_import(town, module_owner):
    person = classed(town)
    text = people_csv(town.people.filter(pk=person.pk)).decode("utf-8-sig")
    header, row = text.splitlines()[:2]
    columns = header.split(",")
    keep = [i for i, name in enumerate(columns) if name != "class_levels"]
    import csv as csv_module
    values = next(csv_module.reader([row]))
    old = ",".join(columns[i] for i in keep) + "\n" + ",".join(
        '"' + values[i].replace('"', '""') + '"' for i in keep) + "\n"
    target = other_town(module_owner)
    import_into(target, read_upload(upload("people.csv", old)))

    copy = target.people.get()
    assert copy.class_levels == [{"class": person.character_class.slug, "levels": person.level}]

"""People and businesses saved under the user's account (models.SavedEntry),
to put into any of their settlements later.

An entry holds the same file as the export of that person or business
(world/transfer.py), so it does not depend on the settlement it came from:
that may be generated again or deleted. Putting it into a settlement is the
import of that file.
"""
import hashlib
import json

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q

from . import transfer
from .details import ensure_details
from .marks import LABEL_LENGTH, TRACE_LENGTH, business_mark_key, find
from .models import Person, SavedEntry
from .relationships import ensure_relationships

SAVED_MOST = 500  # entries of one user


class LibraryFull(Exception):
    """The user has SAVED_MOST entries already."""


def person_file(person):
    ensure_details(person)
    ensure_relationships(person)
    return transfer.people_csv(Person.records.filter(pk=person.pk))


def business_file(business):
    return transfer.businesses_zip(business.settlement, business.settlement.businesses.filter(pk=business.pk))


def content_of(data):
    return transfer.read_upload(ContentFile(data, name="saved"))


def _digest(data):
    """What the file says, so a ZIP's timestamps do not matter."""
    return hashlib.sha256(json.dumps(content_of(data), sort_keys=True).encode()).hexdigest()


def saved_from(settlement, kind, key):
    """The entries saved from this person or business as they are now in the
    settlement (key: as of a bookmark, world/marks.py)."""
    return SavedEntry.objects.filter(owner=settlement.owner, settlement=settlement, kind=kind, key=key, lost=False)


def _save(kind, name, detail, people, settlement, key, data):
    """The entry. Whoever is saved already is not saved twice."""
    entry = saved_from(settlement, kind, key).first()
    if entry:
        return entry
    target = find(settlement, [(kind, key)])[kind, key]
    source = {"settlement": settlement, "key": key, "label": target.label[:LABEL_LENGTH],
              "trace": target.trace[:TRACE_LENGTH], "lost": False}
    owner, digest = settlement.owner, _digest(data)
    # The same copy whose source was gone: this is where it came from.
    entry = SavedEntry.objects.filter(Q(settlement=None) | Q(lost=True), owner=owner, kind=kind, digest=digest).first()
    if entry:
        SavedEntry.objects.filter(pk=entry.pk).update(**source)
        return entry
    if SavedEntry.objects.filter(owner=owner).count() >= SAVED_MOST:
        raise LibraryFull
    return SavedEntry.objects.create(owner=owner, kind=kind, name=name[:200], detail=detail[:300], people=people,
                                     origin=settlement.name[:100], data=data, digest=digest, **source)


def save_person(person):
    detail = [person.race.name, person.class_label if person.character_class else "",
              person.profession.name if person.profession else ""]
    return _save(SavedEntry.Kind.PERSON, person.full_name or f"#{person.number}", ", ".join(filter(None, detail)), 1,
                 person.settlement, str(person.number), person_file(person))


def save_business(business):
    people = set(business.staff.values_list("pk", flat=True)) | ({business.owner_id} - {None})
    return _save(SavedEntry.Kind.BUSINESS, str(business), business.business_type.name, len(people),
                 business.settlement, business_mark_key(business), business_file(business))


@transaction.atomic
def put_into(settlement, entries):
    """Import the entries. Returns (report, people, businesses): the report
    of transfer.import_into for all of them together, the numbers of the
    saved people and the keys of the saved businesses in the settlement."""
    total = {"people": 0, "businesses": 0, "warnings": []}
    people, businesses = [], []
    lookup = transfer._Lookup()
    for entry in entries:
        report = transfer.import_into(settlement, content_of(bytes(entry.data)), lookup)
        for key in total:
            total[key] += report[key]
        if entry.kind == SavedEntry.Kind.PERSON:
            people += [person.number for person in report["created"].values()]
        else:
            businesses += report["business_keys"].values()
    return total, people, businesses


def saved_entries(user, kind=""):
    """A user's entries without their files; kind: "people", "businesses" or
    empty, as in the import boxes."""
    entries = SavedEntry.objects.filter(owner=user).defer("data")
    kind = {"people": SavedEntry.Kind.PERSON, "businesses": SavedEntry.Kind.BUSINESS}.get(kind)
    return entries.filter(kind=kind) if kind else entries

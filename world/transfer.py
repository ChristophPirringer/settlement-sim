"""Exporting and importing people, businesses and settlements as CSV.

Files
- people.csv: one row per person. Rules entries (race, class, deity,
  profession, personality) by slug; the sheet's lists (skills, feats, spells, equipment,
  ...) as JSON in their cell. "key" is the person's number in the settlement
  they come from; partner, mother and father refer to other rows by that key,
  workplace to a business by "<business type>#<number>". "relationships"
  (optional) is JSON: [[key, category, source]], how the person sees others.
- businesses.csv: one row per business: key, type, number, deity, owner,
  fortune, name and standing (optional: older files have none).
- stock.csv (business and settlement ZIPs, optional): one row per thing a
  business has for sale; "business" is the business's key, "item" the
  slug of the SRD item it came from (if any).
- settlement.csv: one row: name, population, seed, terrain tags, sliders,
  dominant races and the generation fingerprint.
- marks.csv (settlement ZIP only, optional): the owner's bookmarks and notes
  (world/marks.py): what ("bookmark" or "note"), kind, key, label, trace,
  lost, text, created (optional: the day and time).
- markers.csv (settlement ZIP only, optional): the owner's markers on the
  town map: name, symbol, text, x, y, map (which map they were placed on).
- hooks.csv (settlement ZIP only, optional): the plot hooks (world/hooks.py):
  number, draw, kind, used, title, the texts, rumours and cast (JSON; the
  cast: [[role, kind, key, label, short, trace, lost]]).
- roles.csv (settlement ZIP only): one row per seat of a settlement role:
  role slug, seat, holder and predecessor (person keys), vacancy.
- organizations.csv (settlement ZIP only, optional): one row per organized
  group: number, kind, name, base (business key), edited, members (JSON:
  [[person key, rank]]).

A single person or a list of people is exported as people.csv; businesses as
a ZIP with businesses.csv and the people.csv of their owners and staff; a
whole settlement as a ZIP with all three, the light records (children,
relatives elsewhere, the dead) included.

Importing adds to a settlement (people.csv, or a businesses ZIP) or creates
a new one (a settlement ZIP). Imported people get new numbers after the
existing ones and businesses the next free number of their type. Links
between rows are kept when both ends are in the file; links to anyone not
in the file are dropped. Unknown rules entries: a row without a known race
is skipped, other unknown entries are left empty; the import reports both.
Imported people and businesses count as edited by hand (generating again
asks first).
"""
import csv
import io
import json
import math
import zipfile
from datetime import UTC

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _

from engine.hook_wording import KINDS as HOOK_KINDS
from rules.map_symbols import SYMBOLS
from rules.models import (
    BusinessType, CharacterClass, Deity, Guild, Item, PersonalityType, Profession, Race, Resource, Role,
)

from .heraldry import imported as imported_arms
from .marks import (
    LABEL_LENGTH, NOTE_KINDS, TRACE_LENGTH, bring_up_to_date, refresh as refresh_marks, settle as settle_marks,
)
from .models import (
    MARKERS_MOST, NOTE_LENGTH, AgeGroup, Bookmark, Business, Hook, HookLink, MapMarker, MaritalStatus, MarkKind, Note, Office, Organization, Person, Presence, Relationship, Secret, Settlement, Sex,
    StockEntry,
    Vacancy,
)

PEOPLE_COLUMNS = [
    "key", "given_name", "family_name", "birth_family_name", "sex", "age", "age_group",
    "presence", "died_years_ago", "race", "class", "level",
    "str", "dex", "con", "int", "wis", "cha", "hit_points", "wealth_gp", "alignment",
    "deity", "profession", "marital_status", "partner", "mother", "father", "workplace",
    "skills", "feats", "class_features", "spellcasting", "equipment", "personal_items",
    "languages",
]
JSON_COLUMNS = {"skills": dict, "feats": list, "class_features": list, "spellcasting": dict,
                "equipment": list, "personal_items": list, "languages": list}
# Read when present (files from before familiars existed import too).
# "detailed": 0 for a person exported before their details were made; the
# importing settlement makes them when the sheet is first opened.
# "class_levels": the class path as JSON ([{"class", "levels"}]); files
# without it use "class" and "level".
SECRETS_MOST, SECRET_LENGTH = 20, 1000  # per person; per text
# "secrets": JSON [{"severity", "text", "knows", "consequence", "contrary",
# "people": {role: key}}], empty for a person whose secrets are not drawn yet.
PEOPLE_OPTIONAL = ["familiar", "detailed", "class_levels", "personality", "relationships", "secrets"]
BUSINESS_COLUMNS = ["key", "business_type", "number", "deity", "owner"]
# Read when present, not required: files from before they existed import too.
BUSINESS_OPTIONAL = ["fortune", "name", "standing"]
# Written for reading only, ignored on import: where it was (district
# number and name, street). An imported business has no district.
BUSINESS_PLACE = ["district", "street"]
# The same for people: their district and household number.
PEOPLE_PLACE = ["district", "household"]
ROLE_COLUMNS = ["role", "seat", "holder", "vacancy", "predecessor"]
ROLE_OPTIONAL = ["guild"]
MARK_COLUMNS = ["what", "kind", "key", "label", "trace", "lost", "text"]
MARK_OPTIONAL = ["created"]
HOOK_COLUMNS = ["number", "draw", "kind", "used", "title", "situation", "truth", "clue", "stakes", "rumours", "cast"]
HOOKS_MOST = 60  # as in world/hooks.py
MARKER_COLUMNS = ["name", "symbol", "text", "x", "y", "map"]
ORGANIZATION_COLUMNS = ["number", "kind", "name", "base", "edited", "members"]
STOCK_COLUMNS = ["business", "name", "description", "tier", "kind", "unit", "price_cp", "quantity",
                 "skill", "dc", "masterwork", "item"]
SETTLEMENT_COLUMNS = ["name", "population", "seed", "tags", "parameters", "dominant_races",
                      "people_fingerprint"]
# Read when present (files from before they existed import too).
STOCK_OPTIONAL = ["origin"]
SETTLEMENT_OPTIONAL = ["resources", "resources_only", "layout_options", "arms", "criminal_groups"]
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_ROWS = 20000


class TransferError(Exception):
    """The file cannot be imported at all (wrong kind, broken, too big)."""


def business_key(business):
    return f"{business.business_type.slug}#{business.number}"


# --- Export ------------------------------------------------------------------------

def _csv(columns, rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    # A byte order mark lets spreadsheet programs read the file as UTF-8.
    return ("﻿" + out.getvalue()).encode("utf-8")


def person_row(person, numbers):
    """One person as a CSV row. numbers: {pk: number} of everyone exported."""
    from .sheet import recompute

    def ref(pk):
        return numbers.get(pk, "") if pk else ""

    recompute(person)  # class features and spells per day, for the file

    return {
        "key": person.number, "given_name": person.given_name, "family_name": person.family_name,
        "birth_family_name": person.birth_family_name, "sex": person.sex, "age": person.age,
        "age_group": person.age_group, "presence": person.presence,
        "died_years_ago": "" if person.died_years_ago is None else person.died_years_ago,
        "race": person.race.slug,
        "class": person.character_class.slug if person.character_class else "",
        "level": person.level,
        **{ability: getattr(person, f"{ability}_score")
           for ability in ("str", "dex", "con", "int", "wis", "cha")},
        "hit_points": person.hit_points, "wealth_gp": person.wealth_gp,
        "alignment": person.alignment, "deity": person.deity.slug if person.deity else "",
        "profession": person.profession.slug if person.profession else "",
        "marital_status": person.marital_status, "partner": ref(person.partner_id),
        "mother": ref(person.mother_id), "father": ref(person.father_id),
        "workplace": business_key(person.workplace) if person.workplace else "",
        **{column: json.dumps(getattr(person, column) or kind(), ensure_ascii=False)
           for column, kind in JSON_COLUMNS.items()},
        "familiar": person.familiar,
        "detailed": int(person.detailed),
        "class_levels": json.dumps(person.class_path, ensure_ascii=False),
        "personality": person.personality.slug if person.personality else "",
        "relationships": json.dumps([[numbers[r.other_id], r.category, r.source]
                                     for r in person.relationships.all() if r.other_id in numbers]),
        "secrets": _secrets_cell(person, set(numbers.values())),
        "district": f"{person.district.number} {person.district.name}" if person.district else "",
        "household": person.household or "",
    }


def _secrets_cell(person, exported):
    if not person.secrets_made:
        return ""
    return json.dumps([{
        "severity": secret.severity, "text": secret.text, "knows": secret.knows, "consequence": secret.consequence,
        "contrary": secret.contrary,
        "people": {role: index + 1 for role, index in (secret.people or {}).items() if index + 1 in exported},
    } for secret in person.secrets.all()], ensure_ascii=False)


def _people(queryset):
    return list(queryset.select_related(
        "race", "character_class", "deity", "profession", "personality", "workplace__business_type",
        "district")
        .prefetch_related("relationships", "secrets").order_by("index"))


def people_csv(queryset):
    people = _people(queryset)
    numbers = {person.pk: person.number for person in people}
    return _csv(PEOPLE_COLUMNS + PEOPLE_OPTIONAL + PEOPLE_PLACE,
                [person_row(person, numbers) for person in people])


def businesses_csv(businesses):
    return _csv(BUSINESS_COLUMNS + BUSINESS_OPTIONAL + BUSINESS_PLACE, [{
        "key": business_key(b), "business_type": b.business_type.slug, "number": b.number,
        "deity": b.deity.slug if b.deity else "", "owner": b.owner.number if b.owner else "",
        "fortune": b.fortune, "name": b.name, "standing": b.standing,
        "district": f"{b.district.number} {b.district.name}" if b.district else "",
        "street": b.street.name if b.street else "",
    } for b in businesses])


def stock_csv(businesses):
    keys = {b.pk: business_key(b) for b in businesses}
    entries = StockEntry.objects.filter(business_id__in=keys).select_related("item").order_by(
        "business_id", "position")
    return _csv(STOCK_COLUMNS + STOCK_OPTIONAL, [{
        "business": keys[e.business_id], "name": e.name, "description": e.description, "tier": e.tier,
        "kind": e.kind, "unit": e.unit, "price_cp": e.price_cp,
        "quantity": "" if e.quantity is None else e.quantity, "skill": e.skill,
        "dc": "" if e.dc is None else e.dc, "masterwork": int(e.masterwork),
        "item": e.item.slug if e.item else "", "origin": e.origin,
    } for e in entries])


def _zip(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return out.getvalue()


def businesses_zip(settlement, businesses):
    """The businesses with their owners and staff."""
    businesses = list(businesses.select_related("business_type", "deity", "owner"))
    people = Person.records.filter(settlement=settlement).filter(
        workplace__in=businesses) | Person.records.filter(
        pk__in=[b.owner_id for b in businesses if b.owner_id])
    return _zip({"businesses.csv": businesses_csv(businesses), "stock.csv": stock_csv(businesses),
                 "people.csv": people_csv(people.distinct())})


def settlement_zip(settlement):
    row = {
        "name": settlement.name, "population": settlement.population, "seed": settlement.seed,
        "tags": json.dumps(settlement.tags or [], ensure_ascii=False),
        "parameters": json.dumps(settlement.parameters or {}, ensure_ascii=False),
        "dominant_races": " ".join(settlement.dominant_races.values_list("slug", flat=True)),
        "people_fingerprint": settlement.people_fingerprint,
        "resources": " ".join(settlement.chosen_resources.values_list("slug", flat=True)),
        "resources_only": int(settlement.resources_only),
        "criminal_groups": int(settlement.criminal_groups),
        "layout_options": json.dumps(settlement.layout_options or {}, ensure_ascii=False),
        "arms": json.dumps(settlement.arms or {}, ensure_ascii=False),
    }
    businesses = list(settlement.businesses.select_related("business_type", "deity", "owner"))
    # Names changed by hand since a mark was made belong in the file too.
    refresh_marks(settlement, [MarkKind.PERSON, MarkKind.BUSINESS])
    marks = [("bookmark", mark) for mark in settlement.bookmarks.all()] + [
        ("note", mark) for mark in settlement.notes.all()]
    return _zip({
        "settlement.csv": _csv(SETTLEMENT_COLUMNS + SETTLEMENT_OPTIONAL, [row]),
        "people.csv": people_csv(Person.records.filter(settlement=settlement)),
        "businesses.csv": businesses_csv(businesses),
        "stock.csv": stock_csv(businesses),
        "roles.csv": _csv(ROLE_COLUMNS + ROLE_OPTIONAL, [{
            "role": office.role.slug, "seat": office.seat,
            "holder": office.holder.number if office.holder else "",
            "vacancy": office.vacancy,
            "predecessor": office.predecessor.number if office.predecessor else "",
            "guild": office.guild.slug if office.guild_id else "",
        } for office in settlement.offices.select_related("role", "holder", "predecessor", "guild")]),
        "marks.csv": _csv(MARK_COLUMNS + MARK_OPTIONAL, [{
            "what": what, "kind": mark.kind, "key": mark.key, "label": mark.label, "trace": mark.trace,
            "lost": int(mark.lost), "text": mark.text if what == "note" else "",
            "created": mark.created_at.isoformat(),
        } for what, mark in marks]),
        "organizations.csv": _csv(ORGANIZATION_COLUMNS, [{
            "number": group.number, "kind": group.kind, "name": group.name,
            "base": business_key(group.base) if group.base_id else "", "edited": int(group.edited),
            "members": json.dumps([[person.number, person.organization_rank] for person in group.members.order_by("index")]),
        } for group in settlement.organizations.select_related("base__business_type")]),
        "hooks.csv": _csv(HOOK_COLUMNS, [{
            **{field: getattr(hook, field) for field in HOOK_COLUMNS if field not in ("used", "rumours", "cast")},
            "used": int(hook.used), "rumours": json.dumps(hook.rumours, ensure_ascii=False),
            "cast": json.dumps([[link.role, link.kind, link.key, link.label, link.short, link.trace, int(link.lost)]
                                for link in hook.links.all()], ensure_ascii=False),
        } for hook in settlement.hooks.prefetch_related("links")]),
        "markers.csv": _csv(MARKER_COLUMNS, [{
            "name": marker.name, "symbol": marker.symbol, "text": marker.text, "x": marker.x, "y": marker.y,
            "map": marker.map_fingerprint} for marker in settlement.map_markers.all()]),
    })


# --- Import ------------------------------------------------------------------------

def _read_csv(data, columns, name):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise TransferError(_("%(file)s is not a UTF-8 text file.") % {"file": name})
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in columns if c not in (reader.fieldnames or ())]
    if missing:
        raise TransferError(_("%(file)s lacks the columns: %(columns)s.")
                           % {"file": name, "columns": ", ".join(missing)})
    rows = list(reader)
    if len(rows) > MAX_ROWS:
        raise TransferError(_("%(file)s has more than %(max)s rows.") % {"file": name, "max": MAX_ROWS})
    return rows


def read_upload(upload):
    """{"people": rows, "businesses": rows?, "settlement": row?} from an uploaded
    .csv (people) or .zip file."""
    if upload.size > MAX_UPLOAD_BYTES:
        raise TransferError(_("The file is larger than 20 MB."))
    data = upload.read()
    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            if "people.csv" not in names:
                raise TransferError(_("The ZIP file has no people.csv."))
            if sum(info.file_size for info in archive.infolist()) > 10 * MAX_UPLOAD_BYTES:
                raise TransferError(_("The ZIP file unpacks to more than 200 MB."))
            content = {"people": _read_csv(archive.read("people.csv"), PEOPLE_COLUMNS, "people.csv")}
            if "businesses.csv" in names:
                content["businesses"] = _read_csv(archive.read("businesses.csv"), BUSINESS_COLUMNS,
                                                  "businesses.csv")
            if "stock.csv" in names:
                content["stock"] = _read_csv(archive.read("stock.csv"), STOCK_COLUMNS, "stock.csv")
            if "roles.csv" in names:
                content["roles"] = _read_csv(archive.read("roles.csv"), ROLE_COLUMNS, "roles.csv")
            if "marks.csv" in names:
                content["marks"] = _read_csv(archive.read("marks.csv"), MARK_COLUMNS, "marks.csv")
            if "hooks.csv" in names:
                content["hooks"] = _read_csv(archive.read("hooks.csv"), HOOK_COLUMNS, "hooks.csv")
            if "organizations.csv" in names:
                content["organizations"] = _read_csv(archive.read("organizations.csv"), ORGANIZATION_COLUMNS,
                                                     "organizations.csv")
            if "markers.csv" in names:
                content["markers"] = _read_csv(archive.read("markers.csv"), MARKER_COLUMNS, "markers.csv")
            if "settlement.csv" in names:
                rows = _read_csv(archive.read("settlement.csv"), SETTLEMENT_COLUMNS, "settlement.csv")
                if len(rows) != 1:
                    raise TransferError(_("settlement.csv must have exactly one row."))
                content["settlement"] = rows[0]
            return content
    return {"people": _read_csv(data, PEOPLE_COLUMNS, upload.name)}


class _Lookup:
    """Rules entries by slug, loaded once per import."""

    def __init__(self):
        self.races = {r.slug: r for r in Race.objects.all()}
        self.classes = {c.slug: c for c in CharacterClass.objects.all()}
        self.deities = {d.slug: d for d in Deity.objects.all()}
        self.professions = {p.slug: p for p in Profession.objects.all()}
        self.business_types = {b.slug: b for b in BusinessType.objects.all()}
        self.personalities = {p.slug: p for p in PersonalityType.objects.all()}


def _int(value, default=0, low=0, high=10**9):
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _choice(value, choices, default):
    return value if value in choices else default


def _class_path(value, classes):
    """A class path from a file, or None if it is missing or not valid (then
    the class and level columns count)."""
    path = _json(value, list)
    if not path or len(path) > 40:
        return None
    clean = []
    for step in path:
        if not isinstance(step, dict) or step.get("class") not in classes:
            return None
        levels = step.get("levels")
        if not isinstance(levels, int) or not 1 <= levels <= 40:
            return None
        clean.append({"class": step["class"], "levels": levels})
    if sum(step["levels"] for step in clean) > 40:
        return None
    return clean


def _json(value, kind):
    try:
        parsed = json.loads(value) if value else kind()
    except (TypeError, ValueError):
        return kind()
    return parsed if isinstance(parsed, kind) else kind()


@transaction.atomic
def import_into(settlement, content, lookup=None):
    """Add the people (and businesses) of an upload to a settlement.

    Returns {"people": n, "businesses": n, "warnings": [text]}.
    """
    lookup = lookup or _Lookup()
    warnings = []
    business_rows = content.get("businesses") or []
    people_rows = content["people"]

    # Businesses first (people point to them), each with the next free number.
    businesses = {}
    for row in business_rows:
        business_type = lookup.business_types.get(row["business_type"])
        if business_type is None:
            warnings.append(_("Business %(key)s skipped: unknown business type %(type)s.")
                            % {"key": row["key"], "type": row["business_type"]})
            continue
        top = settlement.businesses.filter(business_type=business_type).aggregate(Max("number"))
        number = (top["number__max"] or 0) + 1
        deity = lookup.deities.get(row["deity"]) if row["deity"] else None
        if row["deity"] and deity is None:
            warnings.append(_("Business %(key)s: unknown deity %(deity)s left out.")
                            % {"key": row["key"], "deity": row["deity"]})
        businesses[row["key"]] = (Business.objects.create(
            settlement=settlement, business_type=business_type, number=number, deity=deity,
            fortune=_int(row.get("fortune"), 0, -2, 2), name=(row.get("name") or "")[:120],
            standing=_int(row.get("standing"), 0, -2, 2), edited=True), row["owner"])

    # Their stock: rows for businesses not in the file are left out.
    items = dict(Item.objects.values_list("slug", "id"))
    tiers, kinds = set(StockEntry.Tier.values), set(StockEntry.Kind.values)
    stock, positions = [], {}
    for row in content.get("stock") or []:
        business = businesses.get(row["business"], (None, None))[0]
        if business is None or not row["name"]:
            continue
        positions[business.pk] = positions.get(business.pk, -1) + 1
        stock.append(StockEntry(
            business=business, position=positions[business.pk], name=row["name"][:200],
            description=row["description"], tier=_choice(row["tier"], tiers, "poor"),
            kind=_choice(row["kind"], kinds, "goods"), unit=row["unit"][:50],
            price_cp=_int(row["price_cp"], 0), skill=row["skill"][:100],
            quantity=_int(row["quantity"], 0) if row["quantity"] else None,
            dc=_int(row["dc"], 0, 0, 100) if row["dc"] else None, masterwork=row["masterwork"] == "1",
            item_id=items.get(row["item"]),
            origin=row.get("origin") if row.get("origin") in ("local", "import") else ""))
    StockEntry.objects.bulk_create(stock, batch_size=2000)

    next_index = (Person.records.filter(settlement=settlement).aggregate(Max("index"))["index__max"]
                  if Person.records.filter(settlement=settlement).exists() else None)
    next_index = 0 if next_index is None else next_index + 1
    created = {}
    links = []
    for row in people_rows:
        key = row["key"]
        race = lookup.races.get(row["race"])
        if race is None:
            warnings.append(_("Person %(key)s skipped: unknown race %(race)s.")
                            % {"key": key, "race": row["race"]})
            continue
        fields = {}
        for column, model_field, table in (("class", "character_class", lookup.classes),
                                           ("deity", "deity", lookup.deities),
                                           ("profession", "profession", lookup.professions)):
            value = row[column]
            fields[model_field] = table.get(value) if value else None
            if value and fields[model_field] is None:
                warnings.append(_("Person %(key)s: unknown %(what)s %(slug)s left out.")
                                % {"key": key, "what": column, "slug": value})
        person = Person(
            settlement=settlement, index=next_index, race=race,
            given_name=row["given_name"][:40], family_name=row["family_name"][:40],
            birth_family_name=row["birth_family_name"][:40],
            sex=_choice(row["sex"], Sex.values, Sex.FEMALE),
            age=_int(row["age"], 30, 0, 2000),
            age_group=_choice(row["age_group"], AgeGroup.values, AgeGroup.ADULT),
            presence=_choice(row["presence"], Presence.values, Presence.RESIDENT),
            died_years_ago=_int(row["died_years_ago"], None, 0, 2000) if row["died_years_ago"] else None,
            level=_int(row["level"], 1, 1, 40),
            hit_points=_int(row["hit_points"], 0, 0, 30000),
            wealth_gp=_int(row["wealth_gp"], 0),
            alignment=row["alignment"] if len(row["alignment"]) <= 2 else "",
            marital_status=_choice(row["marital_status"], MaritalStatus.values, MaritalStatus.SINGLE),
            edited=True, **fields,
            **{f"{a}_score": _int(row[a], 10, 1, 99) for a in ("str", "dex", "con", "int", "wis", "cha")},
            **{column: _json(row[column], kind) for column, kind in JSON_COLUMNS.items()},
            familiar=(row.get("familiar") or "")[:100],
            detailed=row.get("detailed") != "0",
            personality=lookup.personalities.get(row.get("personality") or ""),
            # Files with relationships bring them; otherwise they are made here.
            related=bool(row.get("relationships")) and row.get("relationships") != "[]",
        )
        path = _class_path(row.get("class_levels"), lookup.classes)
        if path:
            person.class_levels = path
            person.character_class = lookup.classes[path[0]["class"]]
            person.level = sum(step["levels"] for step in path)
        workplace = businesses.get(row["workplace"], (None, None))[0] if row["workplace"] else None
        person.workplace = workplace
        person.save()
        created[key] = person
        links.append((person, row))
        next_index += 1

    # Links inside the file: partners, parents, owners.
    dropped = 0
    for person, row in links:
        changed = False
        for column in ("mother", "father", "partner"):
            if not row[column]:
                continue
            other = created.get(row[column])
            if other is None:
                dropped += 1
                continue
            if column == "partner" and Person.records.filter(partner=other).exclude(pk=person.pk).exists():
                dropped += 1
                continue
            setattr(person, column, other)
            changed = True
        if changed:
            person.save(update_fields=["mother", "father", "partner"])
    # Relationships inside the file.
    categories, sources = set(Relationship.Category.values), set(Relationship.Source.values)
    relationships = []
    for person, row in links:
        seen = set()
        for entry in _json(row.get("relationships"), list):
            if not (isinstance(entry, list) and len(entry) == 3):
                continue
            other = created.get(str(entry[0]))
            if other is None or other.pk == person.pk or other.pk in seen or entry[1] not in categories:
                continue
            seen.add(other.pk)
            relationships.append(Relationship(person=person, other=other, category=entry[1],
                                              source=_choice(entry[2], sources, Relationship.Source.CITIZEN)))
    Relationship.objects.bulk_create(relationships, batch_size=2000)
    _import_secrets(links, created)
    for business, owner_key in businesses.values():
        owner = created.get(owner_key) if owner_key else None
        if owner:
            business.owner = owner
            business.save(update_fields=["owner"])
    if dropped:
        warnings.append(_("%(count)s family links to people outside the file were left out.")
                        % {"count": dropped})
    return {"people": len(created), "businesses": len(businesses), "warnings": warnings,
            "created": created,
            "business_keys": {key: business_key(business) for key, (business, _owner) in businesses.items()}}


@transaction.atomic
def _import_secrets(links, created):
    """The secrets inside the file; a person without them draws them when
    their page is first opened."""
    severities, secrets, made = set(Secret.Severity.values), [], []
    for person, row in links:
        cell = (row.get("secrets") or "").strip()
        if not cell.startswith("["):
            continue
        entries = _json(cell, list)
        made.append(person.pk)
        for number, entry in enumerate([e for e in entries if isinstance(e, dict)][:SECRETS_MOST], 1):
            people = entry.get("people") if isinstance(entry.get("people"), dict) else {}
            secrets.append(Secret(
                person=person, number=number,
                severity=_choice(entry.get("severity"), severities, Secret.Severity.EMBARRASSING),
                **{key: str(entry.get(key) or "")[:SECRET_LENGTH] for key in ("text", "knows", "consequence")},
                contrary=bool(entry.get("contrary")),
                people={str(role): created[str(key)].index for role, key in people.items() if str(key) in created}))
    Person.records.filter(pk__in=made).update(secrets_made=True)
    Secret.objects.bulk_create([secret for secret in secrets if secret.text], batch_size=2000)


def import_settlement(owner, content):
    """A new settlement from a settlement ZIP. Returns (settlement, report)."""
    row = content.get("settlement")
    if row is None:
        raise TransferError(_("This file holds no settlement (settlement.csv is missing)."))
    lookup = _Lookup()
    settlement = Settlement.objects.create(
        owner=owner, name=(row["name"] or _("Imported settlement"))[:100],
        population=_int(row["population"], 100, 1, 10**7), seed=_int(row["seed"], 1),
        tags=_json(row["tags"], list), parameters=_json(row["parameters"], dict),
        people_fingerprint=row["people_fingerprint"][:64],
        resources_only=row.get("resources_only") == "1", criminal_groups=row.get("criminal_groups") == "1",
        layout_options=_layout_options(row.get("layout_options")),
        arms=imported_arms(_json(row.get("arms") or "{}", dict)),
    )
    races = [lookup.races[slug] for slug in row["dominant_races"].split() if slug in lookup.races]
    settlement.dominant_races.set(races)
    settlement.chosen_resources.set(Resource.objects.filter(slug__in=(row.get("resources") or "").split()))
    report = import_into(settlement, content, lookup)
    created, business_keys = report.pop("created"), report.pop("business_keys")
    roles = {role.slug: role for role in Role.objects.all()}
    guilds = {guild.slug: guild for guild in Guild.objects.all()}
    vacancies = set(Vacancy.values)
    offices, skipped = [], set()
    for row in content.get("roles") or []:
        role = roles.get(row["role"])
        if role is None:
            skipped.add(row["role"])
            continue
        offices.append(Office(
            settlement=settlement, role=role, seat=_int(row["seat"], 1, 1, 1000),
            holder=created.get(row["holder"]), predecessor=created.get(row["predecessor"]),
            vacancy=row["vacancy"] if row["vacancy"] in vacancies else "",
            guild=guilds.get(row.get("guild") or "")))
    for office in offices:
        if office.holder is None and not office.vacancy:
            office.vacancy = Vacancy.UNFILLED
    Office.objects.bulk_create(offices, ignore_conflicts=True)
    if skipped:
        report["warnings"].append(_("Unknown roles left out: %(roles)s.") % {"roles": ", ".join(sorted(skipped))})
    # A whole settlement comes as it was: not marked as edited by hand.
    Person.records.filter(settlement=settlement).update(edited=False)
    settlement.businesses.update(edited=False)
    _import_organizations(settlement, content.get("organizations") or [], created, business_keys)
    _import_hooks(settlement, content.get("hooks") or [], created, business_keys)
    _import_marks(settlement, content.get("marks") or [], created, business_keys)
    _import_markers(settlement, content.get("markers") or [])
    return settlement, report


def _import_organizations(settlement, rows, created, business_keys):
    """The organized groups of a settlement ZIP; members who are not in the
    file are left out."""
    from .organizations import RANK_ORDER

    kinds = set(Organization.Kind.values)
    by_key = {business_key(b): b for b in settlement.businesses.select_related("business_type")}
    numbers = set()
    for row in rows:
        number = _int(row["number"], 0, 1, 10**6)
        if row["kind"] not in kinds or not number or number in numbers:
            continue
        numbers.add(number)
        group = Organization.objects.create(
            settlement=settlement, number=number, kind=row["kind"], name=(row["name"] or row["kind"])[:120],
            base=by_key.get(business_keys.get(row["base"], "")), edited=row["edited"] == "1")
        for entry in _json(row["members"], list):
            if not isinstance(entry, list) or len(entry) != 2:
                continue
            person = created.get(str(entry[0]))
            rank = entry[1] if entry[1] in RANK_ORDER else RANK_ORDER[-1]
            if person is not None:
                Person.records.filter(pk=person.pk).update(organization=group, organization_rank=rank)


def _import_hooks(settlement, rows, created, business_keys):
    """The plot hooks of a settlement ZIP, with the numbers people and
    businesses have here. settle() in _import_marks checks whom they name."""
    new_keys = {MarkKind.PERSON: {key: str(person.number) for key, person in created.items()},
                MarkKind.BUSINESS: business_keys}
    links, numbers, draws = [], set(), 0
    for row in rows[:HOOKS_MOST]:
        number = _int(row["number"], 0, 0, 10**6)
        if row["kind"] not in HOOK_KINDS or not number or number in numbers:
            continue
        numbers.add(number)
        rumours = [
            {"text": str(r["text"])[:1000], "verdict": r["verdict"], "where": str(r.get("where", ""))[:200],
             "place": str(r.get("place", ""))[:20], "dc": _int(r.get("dc"), 10, 1, 60)}
            for r in _json(row["rumours"], list)
            if isinstance(r, dict) and isinstance(r.get("text"), str) and r.get("verdict") in ("true", "half", "false")][:6]
        draw = _int(row["draw"], 0, 0, 10**6)
        draws = max(draws, draw + 1)
        hook = Hook.objects.create(
            settlement=settlement, number=number, draw=draw, kind=row["kind"], title=(row["title"] or "")[:200],
            used=row["used"] == "1", rumours=rumours,
            **{field: (row[field] or "")[:5000] for field in ("situation", "truth", "clue", "stakes")})
        roles = set()
        for entry in _json(row["cast"], list)[:20]:
            if not isinstance(entry, list) or len(entry) != 7 or entry[1] not in MarkKind.values or entry[0] in roles:
                continue
            role, kind, key, label, short, trace = (str(part) for part in entry[:6])
            roles.add(role)
            lost = bool(entry[6]) or (kind in new_keys and key not in new_keys[kind])
            if not lost and kind in new_keys:
                key = new_keys[kind][key]
            links.append(HookLink(hook=hook, settlement=settlement, role=role[:20], kind=kind, key=key[:120],
                                  label=label[:LABEL_LENGTH], short=short[:LABEL_LENGTH], trace=trace[:TRACE_LENGTH],
                                  lost=lost))
    HookLink.objects.bulk_create(links)
    bring_up_to_date(settlement, {link.kind for link in links})
    settlement.hook_draws = draws
    Settlement.objects.filter(pk=settlement.pk).update(hook_draws=draws)


def _import_markers(settlement, rows):
    markers = []
    for row in rows[:MARKERS_MOST]:
        try:
            x, y = float(row["x"]), float(row["y"])
        except (TypeError, ValueError):
            continue
        if not row["name"] or not math.hypot(x, y) < 10000:  # also leaves out "nan"
            continue
        markers.append(MapMarker(
            settlement=settlement, name=row["name"][:100], x=x, y=y, text=(row["text"] or "")[:5000],
            symbol=_choice(row["symbol"], SYMBOLS, "pin"), map_fingerprint=(row["map"] or "")[:64]))
    MapMarker.objects.bulk_create(markers)


def _moment(text):
    """A day and time from a file, None if it is not one."""
    try:
        moment = parse_datetime(text or "")
        return timezone.make_aware(moment, UTC) if moment and timezone.is_naive(moment) else moment
    except (ValueError, OverflowError):
        return None


def _import_marks(settlement, rows, created, business_keys):
    """The bookmarks and notes of a settlement ZIP. People and businesses may
    have new numbers here. settle() then checks every mark against what is
    really there: what does not fit is listed as "no longer found"."""
    taken, marks = set(), {Bookmark: [], Note: []}
    new_keys = {MarkKind.PERSON: {key: str(person.number) for key, person in created.items()},
                MarkKind.BUSINESS: business_keys}
    for row in rows:
        model = {"bookmark": Bookmark, "note": Note}.get(row["what"])
        kind, key, text = row["kind"], row["key"] or "", (row["text"] or "")[:NOTE_LENGTH]
        if model is None or kind not in MarkKind.values or (model is Note and (
                not text or kind not in NOTE_KINDS)):
            continue
        lost = row["lost"] == "1" or (kind in new_keys and key not in new_keys[kind])
        if not lost:
            key = new_keys[kind][key] if kind in new_keys else key
            if (model, kind, key) in taken:
                continue
            taken.add((model, kind, key))
        mark = model(settlement=settlement, kind=kind, key=key[:120], label=(row["label"] or "")[:LABEL_LENGTH],
                     trace=(row["trace"] or "")[:TRACE_LENGTH], lost=lost)
        if model is Note:
            mark.text = text
        mark.created_at = _moment(row.get("created")) or mark.created_at
        marks[model].append(mark)
    # The districts and the map must be there before the marks are checked.
    bring_up_to_date(settlement, {mark.kind for new in marks.values() for mark in new})
    for model, new in marks.items():
        model.objects.bulk_create(new, batch_size=1000)
    settle_marks(settlement, MarkKind.values)


def _layout_options(text):
    """The layout choices of an imported settlement: known keys and values only."""
    from engine.districts import LAYOUT_OPTIONS

    options = _json(text or "{}", dict)
    return {key: value for key, value in options.items() if value in LAYOUT_OPTIONS.get(key, ())}

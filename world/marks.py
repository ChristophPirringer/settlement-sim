"""The owner's bookmarks and notes (models.Bookmark, models.Note), and how
they stay with what they were put on.

Generating again deletes the people, businesses and districts and makes new
ones, so a mark does not point to a database row. It keeps
- key: where its target is found: a person's number, "<business type>#<number>",
  a district's number, the index of a building or open place on the map;
- trace: what it was put on: a person's name and race, a business's name, a
  district's type, a building's corners;
- label: its name when last seen.
refresh() brings trace and label up to date before the old rows go, settle()
looks at what is there afterwards: the same trace means the same person or
place, anything else makes the mark "lost". A lost mark is never shown on
someone else's page; it stays in the owner's list, and finds its target
again when a later generation brings it back.
The copies in the owner's account (models.SavedEntry) remember whom they
were saved from in the same way, and plot hooks (models.HookLink) whom and
what they name, and outbreaks (models.Outbreak) where they start.
"""
from collections import namedtuple

from django.urls import reverse
from django.utils.translation import gettext as _

from .models import NOTE_LENGTH, Bookmark, Business, HookLink, MarkKind, Note, Outbreak, Person, SavedEntry

# url: where the target is shown; detail: a short line about it.
Target = namedtuple("Target", "label trace url detail")

MARK_FIELDS = ("pk", "settlement_id", "kind", "key", "label", "trace", "lost")
MAP_KINDS = (MarkKind.BUILDING, MarkKind.PLACE)
NOTE_KINDS = (MarkKind.PERSON, MarkKind.BUSINESS, MarkKind.HOOK)  # what a note can be written on
LABEL_LENGTH = Bookmark._meta.get_field("label").max_length
TRACE_LENGTH = Bookmark._meta.get_field("trace").max_length


def business_mark_key(business):
    return f"{business.business_type.slug}#{business.number}"


def _numbers(keys):
    """The keys that are whole numbers, as {number: key}."""
    return {int(key): key for key in keys if key.isascii() and key.isdigit() and len(key) < 10}


def _people(settlement, keys):
    numbers = _numbers(keys)
    for person in Person.records.filter(settlement=settlement, index__in=[n - 1 for n in numbers]).select_related(
            "race", "character_class", "profession"):
        details = [person.race.name, person.class_label if person.character_class else "",
                   person.profession.name if person.profession else ""]
        yield numbers[person.number], Target(
            person.full_name or f"#{person.number}", f"{person.full_name}|{person.race.slug}",
            reverse("world:person_detail", args=[settlement.pk, person.number]), ", ".join(filter(None, details)))


def _businesses(settlement, keys):
    for business in Business.objects.filter(
            settlement=settlement, business_type__slug__in={key.partition("#")[0] for key in keys}).select_related(
            "business_type", "deity", "district"):
        key = business_mark_key(business)
        if key in keys:
            yield key, Target(
                str(business), f"{business.name}|{business.deity.slug if business.deity else ''}",
                reverse("world:business_detail", args=[settlement.pk, business.pk]),
                business.district.name if business.district else "")


def _districts(settlement, keys):
    numbers = _numbers(keys)
    for district in settlement.districts.filter(number__in=numbers).select_related("district_type", "race"):
        yield numbers[district.number], Target(
            district.name, f"{district.district_type.slug}|{district.race.slug if district.race else ''}",
            reverse("world:district_detail", args=[settlement.pk, district.number]), district.district_type.name)


def _buildings(settlement, keys):
    from .townmap import SEAT_NAMES, building_titles, ensure_homes, ensure_map

    data = ensure_map(settlement)
    lots = data.get("lots") or []
    titles = building_titles(settlement, ensure_homes(settlement, data))
    districts = dict(settlement.districts.values_list("number", "name"))
    for index, key in _numbers(keys).items():
        if index < len(lots):
            lot = lots[index]
            label = titles.get(index) or (str(SEAT_NAMES.get(lot["seat"], lot["seat"])) if lot.get("seat")
                                          else _("Building %(number)s") % {"number": index + 1})
            yield key, Target(label, ",".join(f"{v:.2f}" for v in lot["q"]),
                              f"{reverse('world:town_map', args=[settlement.pk])}?building={index}",
                              districts.get(lot["d"], ""))


def _places(settlement, keys):
    from .townmap import district_rows, ensure_map, harbour_place, open_places, place_kinds

    data = ensure_map(settlement)
    # The same order as open_places: the spaces, then the main market; then the harbour.
    areas = [(space["k"], space["p"], space["d"]) for space in data.get("spaces") or ()]
    if data.get("market") and data.get("lots"):
        areas.append(("main", data["market"]["p"], None))
    districts = district_rows(settlement)
    places = open_places(settlement, data, districts)
    kinds = place_kinds()
    harbour = harbour_place(settlement, data)
    if harbour:
        areas.append(("harbour", data["harbour"]["area"], None))
        places.append(harbour)
        kinds["harbour"] = harbour["kind"]
    for index, key in _numbers(keys).items():
        if index < len(places):
            kind, points, number = areas[index]
            district = districts.get(number)
            yield key, Target(
                places[index]["name"], f"{kind}:" + ",".join(f"{v:.2f}" for point in points[:3] for v in point),
                f"{reverse('world:town_map', args=[settlement.pk])}?place={index}",
                ", ".join(filter(None, [kinds[kind], district.name if district else ""])))


def _hooks(settlement, keys):
    numbers = _numbers(keys)
    for hook in settlement.hooks.filter(number__in=numbers):
        yield numbers[hook.number], Target(hook.title, f"{hook.kind}|{hook.title}",
                                           reverse("world:hook_detail", args=[settlement.pk, hook.number]), "")


FINDERS = {MarkKind.PERSON: _people, MarkKind.BUSINESS: _businesses, MarkKind.DISTRICT: _districts,
           MarkKind.BUILDING: _buildings, MarkKind.PLACE: _places, MarkKind.HOOK: _hooks}


def find(settlement, wanted):
    """{(kind, key): Target} of those of the wanted (kind, key) pairs that
    exist in the settlement now."""
    by_kind = {}
    for kind, key in wanted:
        by_kind.setdefault(kind, set()).add(key)
    return {(kind, key): target for kind, keys in by_kind.items()
            for key, target in FINDERS[kind](settlement, keys)}


def _all_marks(settlement, kinds):
    marks = [mark for model in (Bookmark, Note)
             for mark in model.objects.filter(settlement=settlement, kind__in=kinds)]
    marks += SavedEntry.objects.filter(settlement=settlement, kind__in=kinds).defer("data")
    marks += HookLink.objects.filter(settlement=settlement, kind__in=kinds)
    marks += Outbreak.objects.filter(settlement=settlement, kind__in=kinds).only(*MARK_FIELDS)
    return marks, find(settlement, {(mark.kind, mark.key) for mark in marks})


def _store(mark, target):
    label, trace = target.label[:LABEL_LENGTH], target.trace[:TRACE_LENGTH]
    if mark.lost or (mark.label, mark.trace) != (label, trace):
        type(mark).objects.filter(pk=mark.pk).update(label=label, trace=trace, lost=False)


def refresh(settlement, kinds):
    """Before the rows are replaced: names changed by hand since the mark was
    made count as the target's own."""
    marks, targets = _all_marks(settlement, kinds)
    for mark in marks:
        target = targets.get((mark.kind, mark.key))
        if target and not mark.lost:
            _store(mark, target)


def settle(settlement, kinds):
    """After the rows were replaced: which marks still have their target?"""
    marks, targets = _all_marks(settlement, kinds)
    matching, taken = [], set()
    # First those that are lost, so that one found again has its place free.
    for mark in marks:
        target = targets.get((mark.kind, mark.key))
        if target and target.trace[:TRACE_LENGTH] == mark.trace:
            matching.append((mark, target))
        elif not mark.lost:
            type(mark).objects.filter(pk=mark.pk).update(lost=True)
    for mark, target in sorted(matching, key=lambda row: row[0].lost):
        # Several hooks and outbreaks may name the same person or place.
        spot = (type(mark), mark.kind, mark.key, mark.pk if isinstance(mark, (HookLink, Outbreak)) else None)
        if spot not in taken:
            taken.add(spot)
            _store(mark, target)


def bring_up_to_date(settlement, kinds):
    """Districts and map are remade when a page needs them; do it before
    marks on them are read (remaking them settles the marks)."""
    from .districts import ensure_districts
    from .townmap import ensure_map

    if any(kind in MAP_KINDS for kind in kinds):
        ensure_map(settlement)
    elif MarkKind.DISTRICT in kinds:
        ensure_districts(settlement)


def is_bookmarked(settlement, kind, key):
    return Bookmark.objects.filter(settlement=settlement, kind=kind, key=key, lost=False).exists()


def set_bookmark(settlement, kind, key, on):
    """Add or remove a bookmark. Returns its target, None if there is none."""
    bring_up_to_date(settlement, [kind])
    target = find(settlement, [(kind, key)]).get((kind, key))
    if target is None:
        return None
    if on:
        Bookmark.objects.update_or_create(
            settlement=settlement, kind=kind, key=key, lost=False,
            defaults={"label": target.label[:LABEL_LENGTH], "trace": target.trace[:TRACE_LENGTH]})
    else:
        Bookmark.objects.filter(settlement=settlement, kind=kind, key=key, lost=False).delete()
    return target


def note_on(settlement, kind, key):
    return Note.objects.filter(settlement=settlement, kind=kind, key=key, lost=False).first()


def page_marks(settlement, kind, key):
    """What the page of a person, business or district needs for its bookmark
    button and, for NOTE_KINDS, its note."""
    context = {"bookmark": {"kind": kind.value, "key": key, "on": is_bookmarked(settlement, kind, key)}}
    if kind in NOTE_KINDS:
        context.update(note=note_on(settlement, kind, key), note_length=NOTE_LENGTH)
    return context


def save_note(settlement, kind, key, text):
    """Write the note on a person or business. Returns its target, None if
    there is none."""
    target = find(settlement, [(kind, key)]).get((kind, key))
    if target is None:
        return None
    Note.objects.update_or_create(
        settlement=settlement, kind=kind, key=key, lost=False,
        defaults={"text": text, "label": target.label[:LABEL_LENGTH], "trace": target.trace[:TRACE_LENGTH]})
    return target


def mark_count(settlement):
    return (Bookmark.objects.filter(settlement=settlement).count()
            + Note.objects.filter(settlement=settlement).count())


def mark_rows(settlement):
    """For the list page: {"bookmarks": [(title, rows)], "notes": rows,
    "lost": rows}, each row {"mark", "target", "is_note"}."""
    bring_up_to_date(settlement, set(Bookmark.objects.filter(settlement=settlement)
                                     .order_by().values_list("kind", flat=True)))
    bookmarks = list(Bookmark.objects.filter(settlement=settlement))
    notes = list(Note.objects.filter(settlement=settlement))
    targets = find(settlement, {(mark.kind, mark.key) for mark in bookmarks + notes if not mark.lost})
    sections, note_rows, lost = {}, [], []
    for mark in bookmarks + notes:
        is_note = isinstance(mark, Note)
        target = None if mark.lost else targets.get((mark.kind, mark.key))
        row = {"mark": mark, "target": target, "is_note": is_note}
        if target is None:
            lost.append(row)
        elif is_note:
            note_rows.append(row)
        else:
            sections.setdefault(mark.kind, []).append(row)
    for rows in [*sections.values(), note_rows]:
        rows.sort(key=lambda row: row["target"].label.casefold())
    titles = {MarkKind.PERSON: _("People"), MarkKind.BUSINESS: _("Businesses"), MarkKind.DISTRICT: _("Districts"),
              MarkKind.BUILDING: _("Buildings"), MarkKind.PLACE: _("Squares, parks and other places"),
              MarkKind.HOOK: _("Hooks")}
    return {"bookmarks": [(title, sections[kind]) for kind, title in titles.items() if kind in sections],
            "notes": note_rows, "lost": lost}

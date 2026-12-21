"""Outbreaks in a settlement, stored and applied: diseases (engine/plague.py)
and, with what only they need in world/cults.py, cults (engine/cult.py).

An outbreak is a layer over the settlement: working it out reads the people
and changes nothing. Only apply_day() makes the deaths up to one day real,
and undo() puts everything back it changed. Generating the people again
forgets outcomes and applied deaths (reset_outbreaks); the outbreaks
themselves stay, with their start followed like a bookmark (world/marks.py).
"""
import json
import zlib

from django.db import transaction
from django.db.models import Max, Q
from django.utils.translation import gettext as _, gettext_lazy

from engine import cult as cult_engine
from engine.multiclass import class_totals
from engine.plague import (
    ABILITIES, CHILD, CIRCLES, DAYS_MOST, MEASURES, PATIENTS, SPREAD, STATES, daily_counts, simulate, simulate_districts, steps,
    usual_measures, validate_disease,
)
from engine.progression import base_save
from engine.rng import make_rng
from rules.models import CharacterClass, Deity, Disease, Race

from .districts import ensure_districts, recount
from .marks import LABEL_LENGTH, TRACE_LENGTH, bring_up_to_date, business_mark_key, find
from .models import Business, MarkKind, MaritalStatus, Office, Outbreak, OwnDisease, Person, Presence, Settlement, Vacancy

OUTBREAKS_MOST = 30  # of one settlement
HERE = (Presence.RESIDENT, Presence.CHILD)
# Where people go besides home and work, by whom a business draws
# (BusinessType.customers): each has one place of each kind, and their holy site.
VENUES = {"company": Q(business_type__customers__in=("drink", "entertainment", "night"))
          | Q(business_type__slug__in=("bathers", "barbers")),
          "daily": Q(business_type__customers="daily")}
FOOD = Q(business_type__customers="drink") | Q(business_type__customers="daily", business_type__trade_group="food")
HOLY = ("shrines", "chapels", "temples", "great-temples", "monasteries")
START_KINDS = {MarkKind.PERSON: gettext_lazy("Person"), MarkKind.BUSINESS: gettext_lazy("Business"),
               MarkKind.PLACE: gettext_lazy("Place"), MarkKind.DISTRICT: gettext_lazy("District")}
STATE_LABELS = {"incubating": gettext_lazy("incubating"), "ill": gettext_lazy("ill"),
                "helpless": gettext_lazy("bedridden"), "recovered": gettext_lazy("recovered"),
                "dead": gettext_lazy("dead"), "curious": gettext_lazy("curious"), "member": gettext_lazy("member"),
                "fanatic": gettext_lazy("fanatic"), "left": gettext_lazy("turned away"),
                "arrested": gettext_lazy("arrested")}
PLAGUE, CULT = Outbreak.What.PLAGUE, Outbreak.What.CULT
STATES_OF = {PLAGUE: STATES, CULT: cult_engine.STATES}
STEPS_OF = {PLAGUE: steps, CULT: cult_engine.steps}
CIRCLE_LABELS = {"start": gettext_lazy("at the start"), "household": gettext_lazy("at home"),
                 "family": gettext_lazy("family"), "friends": gettext_lazy("a friend"), "work": gettext_lazy("at work"),
                 "visits": gettext_lazy("tavern, shop or temple"), "district": gettext_lazy("in the district"),
                 "town": gettext_lazy("elsewhere in town")}


def has_people(settlement):
    return bool(settlement.people_fingerprint)


# --- The people as the engine needs them -------------------------------------------------

def _immune(levels):
    if levels.get("paladin", 0) >= 3:
        return "all"  # Divine Health
    return "disease" if levels.get("monk", 0) >= 5 else None  # Purity of Body


def _magic(levels):
    """Remove disease spells a day (3rd level for clerics and druids; a
    paladin's once a week from 6th level)."""
    slots = sum(1 + (levels[c] - 5) // 2 for c in ("cleric", "druid") if levels.get(c, 0) >= 5)
    return slots + ((levels["paladin"] - 6) // 3 + 1) / 7 if levels.get("paladin", 0) >= 6 else slots


def _racial_bonuses(save):
    """{race slug: its bonus on every save of a kind ("fort", "will")}."""
    return {race.slug: sum(effect.get("bonus", 0) for trait in race.traits.all() for effect in trait.effects or ()
                           if effect.get("target") in ("save.all", f"save.{save}") and not effect.get("condition"))
            for race in Race.objects.prefetch_related("traits")}


def food_places(settlement):
    """The businesses that sell food or drink."""
    return frozenset(settlement.businesses.filter(FOOD).values_list("pk", flat=True))


def gather(settlement):
    """(people for engine/plague.simulate, {index: district number}). Adults
    also have "will", their Will save."""
    bonus, bonus_will = _racial_bonuses("fort"), _racial_bonuses("will")
    strong = dict(CharacterClass.objects.values_list("slug", "fort_progression"))
    willed = dict(CharacterClass.objects.values_list("slug", "will_progression"))
    rows = list(Person.records.filter(settlement=settlement, presence__in=HERE).order_by("index").values(
        "pk", "index", "presence", "race__slug", "character_class__slug", "level", "class_levels",
        *[f"{a}_score" for a in ABILITIES], "household", "district__number", "workplace_id", "partner_id", "mother_id",
        "father_id", "deity_id", "profession__category"))
    index_of = {row["pk"]: row["index"] for row in rows}
    children, temples = {}, {}
    for row in rows:
        for parent in (row["mother_id"], row["father_id"]):
            if parent is not None:
                children.setdefault(parent, set()).add(row["index"])
    for pk, deity in settlement.businesses.filter(business_type__slug__in=HOLY).order_by("pk").values_list(
            "pk", "deity_id"):
        temples.setdefault(deity, []).append(pk)
    venues = []  # of each kind: (by district, all)
    for which in VENUES.values():
        found = list(settlement.businesses.filter(which).order_by("pk").values_list("pk", "district__number"))
        near = {}
        for pk, district in found:
            near.setdefault(district, []).append(pk)
        venues.append((near, [pk for pk, _district in found]))
    rng = make_rng(settlement.seed, "visits")
    home = {row["index"]: row["household"] for row in rows}
    people = {}
    for row in rows:
        index, district = row["index"], row["district__number"]
        places = [near.get(district) or every for near, every in venues]
        visits = [some[int(rng.random() * len(some))] for some in places if some]
        holy = temples.get(row["deity_id"]) if row["deity_id"] else None
        if holy:
            visits.append(holy[int(rng.random() * len(holy))])
        family = {index_of.get(row["partner_id"]), index_of.get(row["mother_id"]), index_of.get(row["father_id"])}
        family |= children.get(row["pk"], set()) | children.get(row["mother_id"], set()) | children.get(row["father_id"], set())
        family = sorted(i for i in family - {None, index} if home[i] != row["household"] or row["household"] is None)
        entry = {"household": row["household"], "family": family, "district": district, "healer": False, "magic": 0}
        if row["presence"] == Presence.CHILD:
            people[index] = {**entry, **CHILD, "work": None, "visits": []}
            continue
        levels = class_totals(row["class_levels"] or ([{"class": row["character_class__slug"], "levels": row["level"]}]
                                                      if row["character_class__slug"] else []))
        fort = sum(base_save(level, strong[slug]) for slug, level in levels.items() if slug in strong and level > 0)
        will = sum(base_save(level, willed[slug]) for slug, level in levels.items() if slug in willed and level > 0)
        will += row["wis_score"] // 2 - 5 + bonus_will.get(row["race__slug"], 0)
        if levels.get("paladin", 0) >= 2:  # Divine Grace
            fort += max(0, row["cha_score"] // 2 - 5)
            will += max(0, row["cha_score"] // 2 - 5)
        people[index] = {
            **entry, **{a: row[f"{a}_score"] for a in ABILITIES}, "fort": fort + bonus.get(row["race__slug"], 0),
            "will": will, "immune": _immune(levels), "work": row["workplace_id"], "visits": visits,
            "healer": row["profession__category"] == "healing", "magic": _magic(levels)}
    return people, {index: person["district"] for index, person in people.items()}


# --- Where it starts ------------------------------------------------------------------------

def _able(what):
    """Those an outbreak can start with: no child leads a cult."""
    return (Presence.RESIDENT,) if what == CULT else HERE


def start_target(settlement, kind, key, what=PLAGUE):
    """The marks.Target a start points to, None if there is none."""
    if kind not in START_KINDS or (kind != MarkKind.DISTRICT and not has_people(settlement)):
        return None
    bring_up_to_date(settlement, [kind])
    target = find(settlement, [(kind, key)]).get((kind, key))
    if target and kind == MarkKind.PERSON and not Person.records.filter(
            settlement=settlement, index=int(key) - 1, presence__in=_able(what)).exists():
        return None  # the dead and those who live elsewhere
    return target


def some_start(settlement, infection, seed):
    """(kind, key) of a fitting start: tainted water or filth in an open
    place, tainted food where it is sold, anything else in an inn or shop,
    where one traveller meets many; a person where there is neither."""
    rng = make_rng(seed, "start")
    if not has_people(settlement):
        ensure_districts(settlement)
        numbers = list(settlement.districts.order_by("number").values_list("number", flat=True))
        return (MarkKind.DISTRICT, str(rng.choice(numbers))) if numbers else None
    where = VENUES["company"] | VENUES["daily"]
    if infection == "ingested" and rng.random() < 0.5:
        where = FOOD
    elif infection in ("ingested", "injury"):
        places = _places(settlement)
        if places:
            return MarkKind.PLACE, str(rng.randrange(len(places)))
    busy = [business_mark_key(b) for b in settlement.businesses.filter(where).select_related(
        "business_type").order_by("pk")]
    if busy:
        return MarkKind.BUSINESS, rng.choice(busy)
    indexes = list(settlement.people.order_by("index").values_list("index", flat=True))
    return (MarkKind.PERSON, str(rng.choice(indexes) + 1)) if indexes else None


def _places(settlement):
    from .generation import GENERATION_LIMIT
    from .townmap import district_rows, ensure_map, open_places

    if settlement.population > GENERATION_LIMIT:  # drawn in blocks, without open places
        return []
    return open_places(settlement, ensure_map(settlement), district_rows(settlement))


def search_starts(settlement, text, what=PLAGUE, most=6):
    """[{"kind", "key", "label", "detail"}]: what a start may be called."""
    text, wanted = text.strip(), []
    if not text:
        return []
    if has_people(settlement):
        people = Person.records.filter(settlement=settlement, presence__in=_able(what)).order_by("index")
        if text.lstrip("#").isdecimal() and len(text) < 10:
            people = people.filter(index=int(text.lstrip("#")) - 1)
        else:
            for word in text.split()[:4]:
                people = people.filter(given_name__icontains=word) | people.filter(family_name__icontains=word)
        wanted += [(MarkKind.PERSON, str(index + 1)) for index in people.values_list("index", flat=True)[:most]]
        businesses = settlement.businesses.select_related("business_type").order_by("name", "pk")
        businesses = businesses.filter(name__icontains=text) | businesses.filter(business_type__name__icontains=text)
        wanted += [(MarkKind.BUSINESS, business_mark_key(business)) for business in businesses[:most]]
        wanted += [(MarkKind.PLACE, str(i)) for i, place in enumerate(_places(settlement))
                   if text.casefold() in place["name"].casefold()][:most]
    wanted += [(MarkKind.DISTRICT, str(number)) for number in settlement.districts.filter(
        name__icontains=text).values_list("number", flat=True)[:most]]
    targets = find(settlement, set(wanted))
    return [{"kind": kind.value, "key": key, "label": targets[(kind, key)].label,
             "detail": ", ".join(filter(None, [str(START_KINDS[kind]), targets[(kind, key)].detail]))}
            for kind, key in wanted if (kind, key) in targets]


def start_of(settlement, outbreak, people):
    """The start as simulate() takes it."""
    if outbreak.kind == MarkKind.PERSON:
        return {"person": int(outbreak.key) - 1}
    if outbreak.kind == MarkKind.BUSINESS:
        slug, _sign, number = outbreak.key.partition("#")
        business = Business.objects.get(settlement=settlement, business_type__slug=slug, number=number)
        inside = [i for i, p in people.items() if p["work"] == business.pk or business.pk in p["visits"]]
        if len(inside) >= 10 or business.district_id is None:
            return {"place": outbreak.key, "pool": inside or list(people)}
        # Too few for a circle of their own: its neighbours are customers too.
        number = business.district.number
        return {"place": outbreak.key, "pool": inside * 5 + [i for i, p in people.items() if p["district"] == number]}
    number = int(outbreak.key)
    if outbreak.kind == MarkKind.PLACE:
        data = settlement.map_data or {}
        spaces = [space["d"] for space in data.get("spaces") or ()]
        number = spaces[number] if number < len(spaces) else None  # the main market: everyone passes
    pool = [i for i, p in people.items() if p["district"] == number] if number is not None else []
    return {"place": outbreak.key, "pool": pool or list(people)}


# --- Settings ----------------------------------------------------------------------------------

def disease_choices(user):
    """[(title, [(key, name, numbers)])]: the rules' diseases and one's own."""
    groups = [(_("From the rules"), [(f"rules:{d.slug}", d.name, d.numbers()) for d in
                                     Disease.objects.filter(is_active=True)]),
              (_("My own"), [(f"own:{d.pk}", d.name, d.numbers()) for d in OwnDisease.objects.filter(owner=user)])]
    return [group for group in groups if group[1]]


def number(value, default, low, high):
    """A number from a form within its limits."""
    try:
        return min(high, max(low, float(str(value).replace(",", "."))))
    except (TypeError, ValueError, OverflowError):
        return default


def begin(value, most):
    """When a measure begins: a whole number, None for never."""
    return int(number(value, 0, 0, most)) if str(value if value is not None else "").strip() else None


def clean_settings(row):
    """A disease's settings from a form, every number within its limits."""
    usual = SPREAD.get(row.get("infection"), SPREAD["contact"])
    spread = row.get("spread") or {}
    return {
        "days": int(number(row.get("days"), 120, 1, DAYS_MOST)), "weak_die": number(row.get("weak_die"), 2, 0, 100),
        "source_days": int(number(row.get("source_days"), 7, 1, DAYS_MOST)),
        "source_people": number(row.get("source_people"), 5, 0, 1000),
        # How many of the town's healers and casters help, None: all.
        "healers": begin(row.get("healers"), 1_000_000), "casters": begin(row.get("casters"), 1_000_000),
        "spread": {c: number(spread.get(c), usual[c], 0, 100 if c in ("household", "family") else 10) for c in CIRCLES},
        "measures": {m: begin((row.get("measures") or {}).get(m), DAYS_MOST) for m in MEASURES}}


def suggested_measures(settlement):
    """What this town would do of itself (engine/plague.py usual_measures)."""
    help_ = relief(settlement)  # a city without generated people has healers and casters
    return usual_measures(settlement.effective_parameters, settlement.tag_set, settlement.districts.count(),
                          help_ is None or help_["healers"] > 0, help_ is None or help_["casters"] > 0)


def relief(settlement):
    """Who can help the sick of the whole town while in good health: {"healers",
    "patients" they can look after on any day, "casters" of remove disease,
    "cures" a day, an average}. None without generated people."""
    if not has_people(settlement):
        return None
    healers = settlement.people.filter(profession__category="healing").count()
    able = settlement.people.filter(Q(class_levels__icontains='"cleric"') | Q(class_levels__icontains='"druid"')
                                    | Q(class_levels__icontains='"paladin"'))
    cures = [n for n in (_magic(class_totals(levels)) for levels in able.values_list("class_levels", flat=True)) if n]
    return {"healers": healers, "patients": healers * PATIENTS, "casters": len(cures), "cures": sum(cures)}


def next_number(settlement):
    return (settlement.outbreaks.aggregate(most=Max("number"))["most"] or 0) + 1


def set_start(outbreak, kind, key, target):
    outbreak.kind, outbreak.key, outbreak.lost = kind, key, False
    outbreak.label, outbreak.trace = target.label[:LABEL_LENGTH], target.trace[:TRACE_LENGTH]


# --- The outcome --------------------------------------------------------------------------------

def outcome(outbreak):
    """The stored outcome, worked out first if there is none: {"days",
    "events" (engine/plague.py, engine/cult.py), "districts": {number or None:
    [counts per day]}, "people": how many there are, "what"}; a cult's days
    are weeks. None while its start is lost."""
    if not outbreak.result:
        if outbreak.lost:
            return None
        work_out(outbreak)
    found = json.loads(zlib.decompress(bytes(outbreak.result)))
    found["districts"] = {int(n) if n else None: rows for n, rows in found["districts"].items()}
    found["what"] = outbreak.what
    return found


def work_out(outbreak):
    from . import cults

    settlement = outbreak.settlement
    if outbreak.what == PLAGUE:
        validate_disease(outbreak.disease)
    if has_people(settlement):
        people, district_of = gather(settlement)
        if outbreak.what == CULT:
            people, found = cults.simulate(outbreak, people)
        else:
            found = simulate(outbreak.seed, people, outbreak.disease, outbreak.settings,
                             start_of(settlement, outbreak, people), food_places(settlement))
        found["districts"] = daily_counts(found["events"], found["days"], district_of, STEPS_OF[outbreak.what])
        found["people"] = len(people)
    else:
        ensure_districts(settlement)
        sizes = dict(settlement.districts.values_list("number", "adults"))
        if outbreak.what == CULT:
            found = cult_engine.simulate_districts(sizes, outbreak.cult, cults.engine_settings(outbreak), int(outbreak.key))
        else:
            found = simulate_districts(outbreak.seed, sizes, outbreak.disease, outbreak.settings, int(outbreak.key))
        found["people"] = sum(sizes.values())
    found["districts"] = {"" if n is None else str(n): rows for n, rows in found["districts"].items()}
    outbreak.result = zlib.compress(json.dumps(found, separators=(",", ":")).encode(), 6)
    Outbreak.objects.filter(pk=outbreak.pk).update(result=outbreak.result)


def totals(found):
    """[[how many are in each state] of each day]."""
    rows = [[0] * len(STATES) for _k in range(found["days"] + 1)]
    for days in found["districts"].values():
        for day, counts in enumerate(days):
            rows[day] = [a + b for a, b in zip(rows[day], counts)]
    return rows


def on_day(found, day):
    """[(event, state)] of everyone reached by a day, the latest first."""
    states, steps_of = STATES_OF[found["what"]], STEPS_OF[found["what"]]
    rows = [(event, states[[state for since, state in steps_of(event) if since <= day][-1]])
            for event in found["events"] if event[1] <= day]
    return rows[::-1]


# --- Making it real, and back ------------------------------------------------------------------

def applied_outbreak(settlement):
    """The outbreak that is real now, or None. Only one at a time."""
    return next((o for o in settlement.outbreaks.defer("result") if o.applied), None)


PERSON_FIELDS = ("presence", "died_years_ago", "household", "district_id", "workplace_id", "marital_status", "partner_id",
                 "deity_id", "alignment")


@transaction.atomic
def apply_day(outbreak, day):
    """Everyone dead on that day of the outbreak dies in the settlement: their
    partners are widowed (those who were courting are single again), their
    offices fall vacant and their businesses go to an adult of their
    household, else to the most experienced of the staff. Of a cult, the
    faithful take its faith (world/cults.py). Everyone reached has a note on
    their page as long as it is real (status_note). Returns how many died or
    changed their faith; None if an outbreak is real already. Where nobody is
    reached yet, nothing is made real."""
    from . import cults

    settlement = Settlement.objects.select_for_update().get(pk=outbreak.settlement_id)
    if not has_people(settlement) or applied_outbreak(settlement):
        return None
    found = outcome(outbreak)
    if found is None:
        return None
    if outbreak.what == CULT:
        return cults.convert(outbreak, found, day)
    reached = on_day(found, day)
    if not reached:
        return 0
    indexes = {event[0] for event, state in reached if state == "dead"}
    records = {p.pk: p for p in Person.records.filter(settlement=settlement, presence__in=HERE).only(
        "pk", "index", "level", *[f.removesuffix("_id") for f in PERSON_FIELDS])}
    dead = {pk: p for pk, p in records.items() if p.index in indexes}
    before = {}

    def change(person, **fields):
        old = before.setdefault(str(person.index), {})  # text, as JSON gives it back
        for field, value in fields.items():
            old.setdefault(field, getattr(person, field))
            setattr(person, field, value)

    heirs, staff = {}, {}
    for pk, person in records.items():
        if pk not in dead and person.presence == Presence.RESIDENT:
            heirs.setdefault(person.household, []).append(person)
            staff.setdefault(person.workplace_id, []).append(person)
    businesses = {}
    # Compared here: a plague's dead can be more than a query takes.
    for business in settlement.businesses.all():
        if business.owner_id not in dead:
            continue
        home = heirs.get(dead[business.owner_id].household) if dead[business.owner_id].household else None
        hands = sorted(staff.get(business.pk) or [], key=lambda p: (-p.level, p.index))
        heir = min(home, key=lambda p: p.index) if home else hands[0] if hands else None
        businesses[business.pk] = [business.owner_id, heir.pk if heir else None]
        Business.objects.filter(pk=business.pk).update(owner=heir)
    offices = {}
    for office in settlement.offices.all():
        if office.holder_id not in dead:
            continue
        offices[office.pk] = [office.holder_id, office.vacancy, office.predecessor_id]
        Office.objects.filter(pk=office.pk).update(holder=None, vacancy=Vacancy.DIED, predecessor=office.holder_id)
    # Courting couples part first: a partner may be linked once only.
    for person in dead.values():
        partner = records.get(person.partner_id)
        if partner and partner.pk not in dead:
            if person.marital_status == MaritalStatus.MARRIED:
                change(partner, marital_status=MaritalStatus.WIDOWED)
            else:
                change(partner, marital_status=MaritalStatus.SINGLE, partner_id=None)
                change(person, marital_status=MaritalStatus.SINGLE, partner_id=None)
        change(person, presence=Presence.DECEASED, died_years_ago=0, household=None, district_id=None, workplace_id=None)
    changed = [p for p in records.values() if str(p.index) in before]
    Person.records.bulk_update(changed, [f.removesuffix("_id") for f in PERSON_FIELDS], batch_size=500)
    outbreak.applied = {"day": day, "count": len(dead), "people": before, "offices": offices, "businesses": businesses}
    Outbreak.objects.filter(pk=outbreak.pk).update(applied=outbreak.applied)
    if settlement.districts.exists():
        recount(settlement)
    return len(dead)


@transaction.atomic
def undo(outbreak):
    """Put back what apply_day changed; what was edited by hand since stays,
    except in the same fields."""
    settlement, applied = outbreak.settlement, outbreak.applied
    if not applied:
        return False
    people = {p.index: p for p in Person.records.filter(settlement=settlement).only(
        "pk", "index", *[f.removesuffix("_id") for f in PERSON_FIELDS]) if str(p.index) in applied["people"]}
    alive = set(Person.records.filter(settlement=settlement).values_list("pk", flat=True))
    places = set(settlement.businesses.values_list("pk", flat=True))
    districts = set(settlement.districts.values_list("pk", flat=True))
    known = {"partner_id": alive, "workplace_id": places, "district_id": districts,
             "deity_id": set(Deity.objects.values_list("pk", flat=True))}
    for index, fields in applied["people"].items():
        person = people.get(int(index))
        for field, value in fields.items() if person else ():
            setattr(person, field, None if field in known and value not in known[field] else value)
    Person.records.bulk_update(people.values(), [f.removesuffix("_id") for f in PERSON_FIELDS], batch_size=500)
    for pk, (holder, vacancy, predecessor) in applied["offices"].items():
        if holder in alive:
            Office.objects.filter(pk=pk, settlement=settlement).update(
                holder=holder, vacancy=vacancy, predecessor=predecessor if predecessor in alive else None)
    for pk, (owner, _heir) in applied["businesses"].items():
        if owner in alive:
            Business.objects.filter(pk=pk, settlement=settlement).update(owner=owner)
    Outbreak.objects.filter(pk=outbreak.pk).update(applied={})
    outbreak.applied = {}
    if settlement.districts.exists():
        recount(settlement)
    return True


NOTES = {
    "incubating": gettext_lazy("Infected with %(name)s on day %(day)s, but not ill yet."),
    "ill": gettext_lazy("Ill with %(name)s since day %(day)s."),
    "helpless": gettext_lazy("Bedridden with %(name)s since day %(day)s."),
    "recovered": gettext_lazy("Recovered from %(name)s on day %(day)s."),
    "dead": gettext_lazy("Died of %(name)s on day %(day)s."),
    "curious": gettext_lazy("Curious about “%(name)s” since week %(day)s."),
    "member": gettext_lazy("Member of “%(name)s” since week %(day)s."),
    "fanatic": gettext_lazy("Fanatic of “%(name)s” since week %(day)s."),
    "left": gettext_lazy("Turned away from “%(name)s” in week %(day)s."),
    "arrested": gettext_lazy("Arrested in week %(day)s as a member of “%(name)s”."),
}
LEADER_NOTES = {"fanatic": gettext_lazy("Leader of “%(name)s”."),
                "arrested": gettext_lazy("Arrested in week %(day)s as the leader of “%(name)s”.")}


def status_note(person):
    """What the outbreak that is real now means for a person: {"outbreak",
    "state", "text", "source": the person it came from or None, "where"}.
    None if it has not reached them. Read from the outcome, so it is gone as
    soon as the outbreak is undone."""
    outbreak = applied_outbreak(person.settlement)
    if outbreak is None or not outbreak.result:
        return None
    found, day = outcome(outbreak), outbreak.applied["day"]
    event = next((e for e in found["events"] if e[0] == person.index and e[1] <= day), None)
    if event is None:
        return None
    since, number_ = [step for step in STEPS_OF[outbreak.what](event) if step[0] <= day][-1]
    state = STATES_OF[outbreak.what][number_]
    leads = outbreak.what == CULT and outbreak.kind == MarkKind.PERSON and event[3] == "start"
    return {"outbreak": outbreak, "state": state, "is_cult": outbreak.what == CULT,
            "text": (LEADER_NOTES if leads else NOTES)[state] % {
                "name": outbreak.name if outbreak.what == CULT else outbreak.disease["name"], "day": since},
            "source": Person.records.filter(settlement=person.settlement, index=event[2]).first()
            if event[2] is not None else None, "where": CIRCLE_LABELS.get(event[3], "")}


def illness(person):
    """For the portrait (engine/looks.py): {"disease": the rules' slug or
    None, "infection", "state"} if the disease that is real now has reached
    the person, else None."""
    outbreak = applied_outbreak(person.settlement)
    if outbreak is None or outbreak.what != PLAGUE or not outbreak.result:
        return None
    found, day = outcome(outbreak), outbreak.applied["day"]
    event = next((e for e in found["events"] if e[0] == person.index and e[1] <= day), None)
    if event is None:
        return None
    state = STATES[[number_ for since, number_ in steps(event) if since <= day][-1]]
    choice = outbreak.disease.get("choice") or ""
    return {"disease": choice[len("rules:"):] if choice.startswith("rules:") else None,
            "infection": outbreak.disease.get("infection"), "state": state}


def reset_outbreaks(settlement):
    """After the people were generated again: the outcomes are of others, and
    the deaths made real are gone with them."""
    settlement.outbreaks.update(result=None, applied={})

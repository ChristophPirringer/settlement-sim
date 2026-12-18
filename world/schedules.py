"""Daily schedules of a settlement's inhabitants (engine/schedules.py): what
the plans need from the database, the town's day for the map, worked out
once and kept in memory, and one person's day for their page.

Nothing here is stored but the day numbers (Settlement.day, Person.day).
Everything the plans use is a stored fact that is always there (job,
workplace, faith, household, family, personality, alignment, wealth), never
what is made when a page is first opened (details, relationships, secrets),
so a plan does not change because someone's page was looked at.

The town's day (TownDay) is kept in this server process, as the progress of
a generation job is (world/jobs.py): a small town's is made in the request,
a large one's in a thread while the map shows that it is being made.
"""
import hashlib
import logging
import threading
from array import array
from bisect import bisect_right
from collections import Counter

from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from engine import schedules as engine
from engine.relationships import ADVERSE, CLOSE, FRIENDLY, pair_affinity
from engine.rng import make_rng
from engine.townplots import METRES

from .models import AgeGroup, Business, Office, Person, Presence, Settlement

logger = logging.getLogger(__name__)

INLINE_MOST = 2500     # adults: a town this size has its day made in the request
RUN_INLINE = False     # tests: make every day in the request
CIRCLE = 15            # people per neighbourhood circle (engine.schedules.circle)
WORKMATES = 12         # a larger staff is split into circles of about this size
KEEP = 3               # towns whose day is kept in memory at once
SLOTS_KEPT = 8         # times of day worked out per town and kept

DAY_KIND_LABELS = {
    "ordinary": _lazy("An ordinary day"), "market": _lazy("Market day"), "holy": _lazy("Holy day"),
    "rest": _lazy("Rest day"), "festival": _lazy("Festival"),
}
PASTIME_LABELS = {
    "study": _lazy("Studies"), "pray": _lazy("Prays"), "train": _lazy("Trains with weapons"),
    "music": _lazy("Makes music"), "craft": _lazy("Works on a craft of their own"),
    "games": _lazy("Plays dice or cards"), "garden": _lazy("Tends the garden"), "read": _lazy("Reads"),
    "meditate": _lazy("Meditates"), "wander": _lazy("Walks out into the country"), "mend": _lazy("Mends things"),
    "gossip": _lazy("Chats with the neighbours"),
}
# Groups of the map's counts and dots.
DOT_KINDS = ("walking", "working", "leisure", "watch")
DOT_LABELS = {"walking": _lazy("On the way somewhere"), "working": _lazy("Working outdoors"),
              "leisure": _lazy("Out: shopping, a walk, the festival"), "watch": _lazy("The watch on patrol")}
TOTALS = ("asleep", "home", "work", "out", "walking", "away", "ill")
TOTAL_LABELS = {"asleep": _lazy("Asleep"), "home": _lazy("At home, awake"), "work": _lazy("At work"),
                "out": _lazy("Out and about"), "walking": _lazy("On the way"),
                "away": _lazy("Away from town"), "ill": _lazy("Ill in bed")}

# Codes for the compact plans of a whole town: every activity a plan can
# have, pastimes included, and every kind of place.
ACTIVITY_CODES = tuple(a for a in engine.ACTIVITIES if a != "pastime") + tuple(
    "pastime:" + p for p in engine.PASTIMES)
ACTIVITY = {a: k for k, a in enumerate(ACTIVITY_CODES)}
WHERE_CODES = ("home", "business", "visit", "streets", "market", "green", "fields", "away")
WHERE = {w: k for k, w in enumerate(WHERE_CODES)}


# --- what the plans need --------------------------------------------------------------------

def _sick_indexes(settlement):
    """The indexes of the inhabitants an outbreak that is real now has made
    ill or helpless."""
    from engine.plague import steps

    from .outbreaks import PLAGUE, applied_outbreak, outcome

    outbreak = applied_outbreak(settlement)
    if outbreak is None or outbreak.what != PLAGUE or not outbreak.result:
        return set()
    found, day = outcome(outbreak), outbreak.applied["day"]
    sick = set()
    for event in found["events"]:
        states = [state for since, state in steps(event) if since <= day]
        if states and states[-1] in (1, 2):
            sick.add(event[0])
    return sick


class Facts:
    """A settlement's facts for the plans: the businesses (engine Town), the
    inhabitants (people: {id: engine person}) and who visits whom."""

    def __init__(self, settlement):
        self.settlement = settlement
        self.seed = settlement.seed
        rows = list(Business.objects.filter(settlement=settlement).values_list(
            "pk", "district__number", "business_type__slug", "business_type__hours", "business_type__customers",
            "business_type__holy_site", "deity_id", "owner_id"))
        self.business_hours = {}
        customers, holy, by_type = {}, {}, {}
        for pk, district, slug, hours, need, holy_site, deity, _owner in rows:
            self.business_hours[pk] = hours
            by_type.setdefault(slug, []).append((pk, district))
            if holy_site:
                holy.setdefault(deity, []).append((pk, district))
            if need:
                customers.setdefault(need, []).append((pk, district, hours))
        self.owner_of = {pk: owner for pk, *_rest, owner in rows if owner}
        self.owns = {}
        for pk, owner in self.owner_of.items():
            self.owns.setdefault(owner, []).append(pk)
        self.town = engine.Town(customers, holy, settlement.population > 400 and bool(customers.get("daily")))

        people = list(Person.objects.filter(settlement=settlement).exclude(age_group=AgeGroup.CHILD).values_list(
            "pk", "index", "race__slug", "age_group", "character_class__slug", "class_levels",
            "profession__category", "profession__work_hours", "workplace_id", "deity_id", "personality__code",
            "alignment", "wealth_gp", "organization__kind", "organization__base_id", "district__number",
            "household", "mother_id", "father_id", "partner_id", "marital_status", "day"))
        # The main faith: the deity with the most followers.
        faiths = Counter(row[9] for row in people if row[9])
        self.main_deity = faiths.most_common(1)[0][0] if faiths else None
        sick = _sick_indexes(settlement)
        offices = self._office_seats(by_type)
        wealth_order = sorted(row[12] or 0 for row in people)
        district_sizes = Counter(row[15] for row in people)
        self.people, self.day_of = {}, {}
        for (pk, index, race, group, class_slug, class_levels, category, work_hours, workplace, deity,
             personality, alignment, wealth, org, org_base, district, household, mother, father, partner,
             marital, own_day) in people:
            classes = {step["class"] for step in class_levels or ()} or ({class_slug} if class_slug else set())
            rank = bisect_right(wealth_order, wealth or 0) / max(1, len(wealth_order))
            self.people[pk] = {
                "id": pk, "index": index, "race": race, "age_group": group, "classes": classes,
                "category": category, "work_hours": work_hours or "", "workplace": workplace,
                "workplace_hours": self.business_hours.get(workplace), "owner": workplace in self.owns.get(pk, ()),
                "office": offices.get(pk), "deity": deity, "faith_town": deity is not None and deity == self.main_deity,
                "personality": personality, "alignment": alignment, "wealth": rank,
                "perform": category == "performance", "craft": category == "craft", "sick": index in sick,
                "org": org, "org_base": org_base, "district": district, "household": household,
                "mother": mother, "father": father, "partner": partner,
                "single": marital not in ("married",), "shift": engine.shift_of(self.seed, index),
                "circle": engine.circle(self.seed, index, round(district_sizes[district] / CIRCLE)),
            }
            self.day_of[pk] = own_day or settlement.day
        self.kind = engine.day_kind(self.seed, settlement.day, market=self.town.market,
                                    holy=self.main_deity is not None)
        self._friends = None

    def _office_seats(self, by_type):
        """{holder id: business id}: where an office holder sits, for those
        whose role has a building in the settlement."""
        seats = {}
        for holder, businesses in Office.objects.filter(settlement=self.settlement, holder__isnull=False).values_list(
                "holder_id", "role__businesses"):
            for slug in businesses or ():
                if by_type.get(slug):
                    seats.setdefault(holder, by_type[slug][holder % len(by_type[slug])][0])
                    break
        return seats

    # Who visits whom: kin in other households, workmates, and a circle of
    # neighbours in the district, those they get on with.
    def friends(self):
        """{id: [(other id, weight)]}, the same both ways."""
        if self._friends is not None:
            return self._friends
        people = self.people
        traits = {p["index"]: {"personality": p["personality"], "alignment": p["alignment"]}
                  for p in people.values()}
        pairs = {}

        def consider(a, b, kin=False):
            if a == b or (a, b) in pairs:
                return
            first, second = people[a], people[b]
            if first["household"] is not None and first["household"] == second["household"]:
                return
            affinity = pair_affinity(self.seed, first["index"], second["index"], traits)
            if kin:
                weight = 3 if affinity > ADVERSE else 0
            else:
                weight = (1 + (2 if affinity >= CLOSE else 0)) if affinity >= FRIENDLY else 0
            pairs[(a, b)] = pairs[(b, a)] = weight

        children = {}
        for pk, p in people.items():
            for parent in (p["mother"], p["father"]):
                if parent in people:
                    consider(pk, parent, kin=True)
                    children.setdefault(parent, []).append(pk)
        for siblings in children.values():
            for k, a in enumerate(siblings):
                for b in siblings[k + 1:]:
                    consider(a, b, kin=True)
        staff = {}
        for pk, p in people.items():
            if p["workplace"]:
                staff.setdefault(p["workplace"], []).append(pk)
        for business, members in staff.items():
            owner = self.owner_of.get(business)
            if owner in people and owner not in members:
                members = members + [owner]
            groups = {}
            for pk in members:
                groups.setdefault(engine.circle(self.seed, people[pk]["index"], len(members) // WORKMATES),
                                  []).append(pk)
            for group in groups.values():
                for k, a in enumerate(group):
                    for b in group[k + 1:]:
                        consider(a, b)
        circles = {}
        for pk, p in people.items():
            circles.setdefault((p["district"], p["circle"]), []).append(pk)
        for group in circles.values():
            for k, a in enumerate(group):
                for b in group[k + 1:]:
                    consider(a, b)
        found = {}
        for (a, b), weight in pairs.items():
            if weight:
                found.setdefault(a, []).append((b, weight))
        for rows in found.values():
            rows.sort()
        self._friends = found
        return found

    def person(self, pk):
        """The engine's person, with their friends."""
        return dict(self.people[pk], friends=self.friends().get(pk, ()))

    def first(self, pk):
        """The first pass of a person's day (visits not settled)."""
        return engine.plan_day(self.seed, self.day_of[pk], self.kind, self.person(pk), self.town)


def person_day(person):
    """A person's day for their page: {"kind", "rows": [{"start", "end",
    "text", "url", "place"}], "guests": [(start, end, person)], "own": a day
    of their own}. None for anyone without a day (children, the dead)."""
    if not person.is_resident or person.age_group == AgeGroup.CHILD:
        return None
    settlement = person.settlement
    facts = Facts(settlement)
    if person.pk not in facts.people:
        return None
    friends = facts.friends()
    # Their own plan needs the first pass of their friends; who visits them
    # needs their friends' plans settled, so their friends' friends' too.
    ring = {person.pk} | {other for other, _w in friends.get(person.pk, ())}
    wider = ring | {other for pk in ring for other, _w in friends.get(pk, ())}
    firsts = {pk: facts.first(pk) for pk in wider}
    mine = engine.resolve_visits(facts.seed, facts.day_of[person.pk], person.pk, firsts[person.pk],
                                 friends.get(person.pk, ()), firsts)
    guests = []
    for pk in ring - {person.pk}:
        settled = engine.resolve_visits(facts.seed, facts.day_of[pk], pk, firsts[pk], friends.get(pk, ()), firsts)
        guests += [(start, end, pk) for start, end, activity, where, ref in settled
                   if where == "visit" and ref == person.pk]
    names = _names(settlement, {ref for *_x, where, ref in mine if where == "visit"} | {g[2] for g in guests},
                   {ref for *_x, where, ref in mine if where == "business"})
    rows = [_row(settlement, person, block, names, facts) for block in mine]
    return {
        "kind": day_label(facts), "own": person.day is not None and person.day != settlement.day,
        "rows": rows,
        "guests": [{"start": clock(start), "end": clock(end), "person": names["people"][pk]}
                   for start, end, pk in sorted(guests) if pk in names["people"]],
    }


def day_label(facts):
    label = str(DAY_KIND_LABELS[facts.kind])
    if facts.kind == "holy" and facts.main_deity:
        from rules.models import Deity

        deity = Deity.objects.filter(pk=facts.main_deity).values_list("name", flat=True).first()
        if deity:
            label = _("Holy day of %(deity)s") % {"deity": deity}
    return label


def clock(minute):
    minute %= engine.DAY
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _names(settlement, people, businesses):
    return {
        "people": {p.pk: p for p in Person.records.filter(settlement=settlement, pk__in=people)},
        "businesses": {b.pk: b for b in Business.objects.filter(settlement=settlement, pk__in=businesses)
                       .select_related("business_type")},
    }


def describe(activity, where):
    """What someone does, in plain words, without the place: the place is
    always said after it ("Works" "outside the town")."""
    if activity.startswith("pastime:"):
        return str(PASTIME_LABELS.get(activity.split(":", 1)[1], _("Spends the time at home")))
    texts = {
        "sleep": _("Asleep"), "trance": _("In trance (an elf rests four hours)"), "home": _("At home"),
        "meal": _("Has a meal"), "eat-out": _("Eats out"), "errand": _("Runs an errand"),
        "market": _("Shopping"), "worship": _("Prays"), "service": _("At the holy day's service"),
        "visit": _("Visits"), "drink": _("Has a drink"), "entertainment": _("Out for the evening"),
        "night-out": _("Out for the night"), "meeting": _("Meets the others of the organization"),
        "walk": _("Takes a walk"), "ill": _("Ill in bed"), "care": _("Sees a healer"),
        "festival": _("At the festival"),
        "work": _("Works"),   # the place is said after it
    }
    return texts.get(activity, activity)


def _row(settlement, person, block, names, facts):
    start, end, activity, where, ref = block
    row = {"start": clock(start), "end": clock(end), "text": describe(activity, where), "place": "", "url": ""}
    if where == "business" and ref in names["businesses"]:
        business = names["businesses"][ref]
        row["place"], row["url"] = str(business), reverse("world:business_detail", args=[settlement.pk, business.pk])
    elif where == "visit" and ref in names["people"]:
        other = names["people"][ref]
        row["place"], row["url"] = other.full_name, reverse("world:person_detail", args=[settlement.pk, other.number])
    elif where == "streets":
        row["place"] = _("in the streets")
    elif where == "market":
        row["place"] = _("at the market")
    elif where == "green":
        row["place"] = _("on a green or square")
    elif where == "fields":
        row["place"] = _("outside the town")
    elif where == "away":
        row["place"] = _("away from town")
    elif activity not in ("sleep", "trance", "home", "ill"):
        row["place"] = _("at home")
    return row


def another_day(person):
    """Give a person a day of their own: a new number, never the town's."""
    rng = make_rng(person.settlement.seed, "another day", person.pk, person.day or 0, person.settlement.day)
    number = rng.randint(2, 10 ** 9)
    if number == person.settlement.day:
        number += 1
    Person.objects.filter(pk=person.pk).update(day=number)
    person.day = number
    forget(person.settlement_id)


def new_day(settlement):
    """The next day for the whole town; everyone's own day ends."""
    settlement.day += 1
    Settlement.objects.filter(pk=settlement.pk).update(day=settlement.day)
    Person.records.filter(settlement=settlement).exclude(day=None).update(day=None)
    forget(settlement.pk)


# --- the town's day for the map ------------------------------------------------------------

_days = {}         # settlement pk -> TownDay (most recently used last)
_running = {}      # settlement pk -> (fingerprint, thread)
_failed = {}       # settlement pk -> fingerprint whose making failed
_lock = threading.Lock()


def fingerprint(settlement):
    """Changes whenever a plan could: the day numbers, the people's stored
    facts, the businesses, the map's homes, an outbreak made real."""
    digest = hashlib.sha256()
    digest.update(repr((settlement.day, (settlement.homes_data or {}).get("fingerprint"),
                        settlement.map_fingerprint)).encode())
    for row in Person.objects.filter(settlement=settlement).exclude(age_group=AgeGroup.CHILD).order_by("pk").values_list(
            "pk", "day", "workplace_id", "profession_id", "deity_id", "organization_id", "household", "district_id",
            "age_group", "class_levels", "alignment", "wealth_gp", "personality_id", "marital_status"):
        digest.update(repr(row).encode())
    digest.update(repr(list(Business.objects.filter(settlement=settlement).order_by("pk").values_list(
        "pk", "business_type_id", "district_id", "owner_id", "deity_id"))).encode())
    digest.update(repr(list(Office.objects.filter(settlement=settlement).order_by("pk").values_list(
        "pk", "holder_id"))).encode())
    from .outbreaks import applied_outbreak

    outbreak = applied_outbreak(settlement)
    digest.update(repr((outbreak.pk, outbreak.applied) if outbreak else None).encode())
    return digest.hexdigest()


def forget(settlement_pk):
    with _lock:
        _days.pop(settlement_pk, None)
        _failed.pop(settlement_pk, None)


def has_day(settlement):
    """Whether this settlement has people whose day can be shown."""
    return Person.objects.filter(settlement=settlement).exclude(age_group=AgeGroup.CHILD).exists()


def town_day_state(settlement):
    """{"status": "ready" | "making" | "failed" | "none"}; starts making the
    day (in the request for a small town, else in a thread) when it is not
    there or out of date."""
    if not has_day(settlement):
        return {"status": "none"}
    print_ = fingerprint(settlement)
    with _lock:
        known = _days.get(settlement.pk)
        if known and known.fingerprint == print_:
            _days[settlement.pk] = _days.pop(settlement.pk)   # most recently used
            return {"status": "ready", "day": known}
        if _failed.get(settlement.pk) == print_:
            return {"status": "failed"}
        running = _running.get(settlement.pk)
        if running and running[0] == print_ and running[1].is_alive():
            return {"status": "making"}
        adults = Person.objects.filter(settlement=settlement).exclude(age_group=AgeGroup.CHILD).count()
        inline = RUN_INLINE or adults <= INLINE_MOST
        if not inline:
            thread = threading.Thread(target=_make, args=(settlement.pk, print_), daemon=True,
                                      name=f"town-day-{settlement.pk}")
            _running[settlement.pk] = (print_, thread)
            thread.start()
            return {"status": "making"}
    _make(settlement.pk, print_, inline=True)
    with _lock:
        known = _days.get(settlement.pk)
    if known and known.fingerprint == print_:
        return {"status": "ready", "day": known}
    return {"status": "failed"}


def cached_day(settlement_pk):
    with _lock:
        return _days.get(settlement_pk)


def _make(pk, print_, inline=False):
    from django.db import connection

    try:
        settlement = Settlement.objects.get(pk=pk)
        day = TownDay(settlement, print_)
    except Exception:  # noqa: BLE001 - the thread must end, whatever went wrong
        logger.exception("Making the day of settlement %s failed", pk)
        with _lock:
            _failed[pk] = print_
    else:
        with _lock:
            _days.pop(pk, None)
            _days[pk] = day
            while len(_days) > KEEP:
                _days.pop(next(iter(_days)))
    finally:
        with _lock:
            _running.pop(pk, None)
        if not inline:
            connection.close()


class TownDay:
    """Everyone's plan for the town's day, compact, and where on the map
    each kind of place lies."""

    def __init__(self, settlement, print_):
        from .townmap import ensure_homes, ensure_map

        self.fingerprint = print_
        self.settlement_pk = settlement.pk
        facts = Facts(settlement)
        self.kind = facts.kind
        self.label = day_label(facts)
        friends = facts.friends()
        firsts = {pk: facts.first(pk) for pk in facts.people}
        engine.settle_visits(facts.seed, facts.day_of, firsts, friends)
        self.plans = {}
        for pk, blocks in firsts.items():
            flat = array("i")
            for start, _end, activity, where, ref in blocks:
                flat.extend((start, ACTIVITY[activity], WHERE[where], ref or 0))
            self.plans[pk] = flat
        self.household = {pk: p["household"] for pk, p in facts.people.items()}
        self.district = {pk: p["district"] for pk, p in facts.people.items()}
        data = ensure_map(settlement)
        homes = ensure_homes(settlement, data)
        self.places = Places(data, homes, settlement.seed)
        self.slots = {}

    def block(self, pk, minute):
        """(start, activity, where, ref, next start or None, next where,
        next ref) of a person at that minute."""
        flat = self.plans[pk]
        count = len(flat) // 4
        k = 0
        while k + 1 < count and flat[4 * (k + 1)] <= minute:
            k += 1
        nxt = ((flat[4 * (k + 1)], WHERE_CODES[flat[4 * (k + 1) + 2]], flat[4 * (k + 1) + 3]) if k + 1 < count
               else (None, None, None))
        return (flat[4 * k], ACTIVITY_CODES[flat[4 * k + 1]], WHERE_CODES[flat[4 * k + 2]], flat[4 * k + 3]) + nxt

    def at(self, slot):
        """The town at a time of the dial (slot: half hours from midnight),
        kept for a few slots: {"lots": [[lot, people, awake]], "dots": [[x,
        y, kind, person id]], "totals": {group: count}, "where": {person id:
        lot}}."""
        if slot in self.slots:
            return self.slots[slot]
        minute = slot * engine.STEP
        places = self.places
        lots, dots, totals, where_of = {}, [], Counter(), {}
        for pk in self.plans:
            start, activity, where, ref, next_start, next_where, next_ref = self.block(pk, minute)
            here = places.point(self, pk, where, ref, slot)
            # On the way to the next place: the walk ends when it begins.
            if next_start is not None and (next_where, next_ref) != (where, ref):
                there = places.point(self, pk, next_where, next_ref, slot)
                if here and there:
                    metres = ((here[0] - there[0]) ** 2 + (here[1] - there[1]) ** 2) ** 0.5 * METRES
                    walk = engine.walk_minutes(metres)
                    if next_start - walk <= minute < next_start:
                        share = 1 - (next_start - minute) / walk
                        x, y = places.on_street(here[0] + (there[0] - here[0]) * share,
                                                here[1] + (there[1] - here[1]) * share)
                        dots.append([round(x, 2), round(-y, 2), 0, pk])
                        totals["walking"] += 1
                        continue
            if where == "away":
                totals["away"] += 1
                continue
            # A meal where they work is part of the working day.
            working = activity == "work" or (activity == "meal" and where != "home")
            if where in engine.OUTDOORS:
                kind = 3 if working and self.is_watch(pk) else (1 if working else 2)
                totals["work" if working else "out"] += 1
                if here:
                    dots.append([round(here[0], 2), round(-here[1], 2), kind, pk])
                continue
            group = ("asleep" if activity in ("sleep", "trance") else "ill" if activity == "ill"
                     else "work" if working else "home" if where == "home" else "out")
            totals[group] += 1
            lot = places.lot_of(self, pk, where, ref)
            if lot is not None:
                row = lots.setdefault(lot, [lot, 0, 0])
                row[1] += 1
                if activity not in ("sleep", "trance", "ill"):
                    row[2] += 1
                where_of[pk] = lot
        found = {"lots": sorted(lots.values()), "dots": dots, "totals": dict(totals), "where": where_of}
        self.slots[slot] = found
        while len(self.slots) > SLOTS_KEPT:
            self.slots.pop(next(iter(self.slots)))
        return found

    def is_watch(self, pk):
        flat = self.plans[pk]
        return any(ACTIVITY_CODES[flat[k + 1]] == "work" and WHERE_CODES[flat[k + 2]] == "business"
                   for k in range(0, len(flat), 4))


class Places:
    """Where the kinds of place lie on the map (engine/townmap.py data):
    buildings by household and business, streets, markets, greens and
    fields per district."""

    def __init__(self, data, homes, seed):
        self.seed = seed
        lots = data.get("lots") or []
        self.lot_centre = [(sum(lot["q"][0::2]) / 4, sum(lot["q"][1::2]) / 4) for lot in lots]
        self.household_lot, self.business_lot = {}, {}
        for index, home in (homes or {}).items():
            if home.get("b"):
                self.business_lot.setdefault(home["b"], index)
            for household in home.get("h", ()):
                self.household_lot.setdefault(household, index)
        vertices = data["vertices"]
        self.streets, self.grid = {}, {}
        farms = []
        for cell in data["cells"]:
            points = [vertices[i] for i in cell["v"]]
            if cell["k"] in ("town", "plaza"):
                line = self.streets.setdefault(cell.get("d"), [])
                for k, (x1, y1) in enumerate(points):
                    x2, y2 = points[(k + 1) % len(points)]
                    steps = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 / 0.3))
                    for s in range(steps):
                        point = (x1 + (x2 - x1) * s / steps, y1 + (y2 - y1) * s / steps)
                        line.append(point)
                        self.grid.setdefault((int(point[0] // 1), int(point[1] // 1)), []).append(point)
            elif cell["k"] == "farm":
                farms.append(points)
        self.all_streets = [p for line in self.streets.values() for p in line]
        self.farms = farms
        markets, greens = [], []
        for space in data.get("spaces") or ():
            (markets if space["k"] in ("market", "square") else greens).append(space["p"])
        if data.get("market"):
            markets.append(data["market"]["p"])
        self.markets = markets or greens
        self.greens = greens or markets

    def _rng(self, pk, slot, what):
        return make_rng(self.seed, "map dot", pk, slot, what)

    def _in(self, polygon, rng):
        """A point inside a convex polygon."""
        a = polygon[0]
        k = rng.randrange(1, len(polygon) - 1)
        b, c = polygon[k], polygon[k + 1]
        r1, r2 = rng.random(), rng.random()
        if r1 + r2 > 1:
            r1, r2 = 1 - r1, 1 - r2
        return a[0] + r1 * (b[0] - a[0]) + r2 * (c[0] - a[0]), a[1] + r1 * (b[1] - a[1]) + r2 * (c[1] - a[1])

    def lot_of(self, day, pk, where, ref):
        if where == "home":
            return self.household_lot.get(day.household.get(pk))
        if where == "business":
            return self.business_lot.get(ref)
        if where == "visit":
            return self.household_lot.get(day.household.get(ref))
        return None

    def point(self, day, pk, where, ref, slot):
        """(x, y) in map units of a kind of place for that person, or None."""
        if where in ("home", "business", "visit"):
            lot = self.lot_of(day, pk, where, ref)
            if lot is not None:
                return self.lot_centre[lot]
            line = self.streets.get(day.district.get(pk if where != "visit" else ref)) or self.all_streets
            if not line:
                return None
            # No building of their own on the map (a village, a city drawn in
            # blocks): a spot of their own in the district.
            digest = hashlib.blake2b(f"{self.seed}:spot:{where}:{pk if where == 'home' else ref}".encode(),
                                     digest_size=4).digest()
            return line[int.from_bytes(digest, "big") % len(line)]
        rng = self._rng(pk, slot, where)
        if where == "streets":
            line = self.streets.get(day.district.get(pk)) or self.all_streets
            if not line:
                return None
            # Not all in a row down the middle of the street.
            x, y = rng.choice(line)
            return x + rng.uniform(-0.15, 0.15), y + rng.uniform(-0.15, 0.15)
        if where == "market" and self.markets:
            return self._in(rng.choice(self.markets), rng)
        if where == "green" and self.greens:
            return self._in(rng.choice(self.greens), rng)
        if where == "fields" and self.farms:
            return self._in(self.farms[make_rng(self.seed, "field", pk).randrange(len(self.farms))], rng)
        if where in ("market", "green"):
            line = self.streets.get(day.district.get(pk)) or self.all_streets
            return rng.choice(line) if line else None
        return None

    def on_street(self, x, y):
        """The nearest street point to (x, y), so walkers keep to the streets."""
        best, distance = (x, y), None
        cx, cy = int(x // 1), int(y // 1)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for px, py in self.grid.get((cx + dx, cy + dy), ()):
                    d = (px - x) ** 2 + (py - y) ** 2
                    if distance is None or d < distance:
                        best, distance = (px, py), d
        return best


def person_at(settlement, day, pk, slot):
    """A person at a time of the dial, for a dot or a building on the map:
    {"name", "url", "text", "place", "place_url"}."""
    minute = slot * engine.STEP
    start, activity, where, ref, next_start, next_where, next_ref = day.block(pk, minute)
    person = Person.records.filter(settlement=settlement, pk=pk).first()
    if person is None:
        return None
    walking = False
    if next_start is not None and (next_where, next_ref) != (where, ref):
        found = day.at(slot)
        walking = any(dot[3] == pk and dot[2] == 0 for dot in found["dots"])
    names = _names(settlement, {ref, next_ref} if "visit" in (where, next_where) else set(),
                   {r for w, r in ((where, ref), (next_where, next_ref)) if w == "business"})
    if walking:
        target = _row(settlement, person, (next_start, next_start, "walk", next_where, next_ref), names, None)
        place = {"home": _("home"), "streets": _("the streets"), "market": _("the market"),
                 "green": _("a green or square"), "fields": _("the fields outside the town"),
                 "away": _("the road out of town")}.get(next_where, target["place"])
        return {"name": person.full_name, "url": reverse("world:person_detail", args=[settlement.pk, person.number]),
                "text": _("On the way"), "place": place, "place_url": target["url"], "to": True}
    row = _row(settlement, person, (start, start, activity, where, ref), names, None)
    return {"name": person.full_name, "url": reverse("world:person_detail", args=[settlement.pk, person.number]),
            "text": row["text"], "place": row["place"], "place_url": row["url"], "to": False}


def people_in(settlement, day, lot, slot, most=60):
    """Who is in a building at a time of the dial: [{"name", "url", "text"}]."""
    found = day.at(slot)
    pks = [pk for pk, at in found["where"].items() if at == lot]
    people = {p.pk: p for p in Person.records.filter(settlement=settlement, pk__in=pks[:most])}
    rows = []
    for pk in pks[:most]:
        if pk not in people:
            continue
        start, activity, where, ref, *_next = day.block(pk, slot * engine.STEP)
        rows.append({"name": people[pk].full_name, "text": describe(activity, where),
                     "url": reverse("world:person_detail", args=[settlement.pk, people[pk].number])})
    rows.sort(key=lambda row: row["name"])
    return {"rows": rows, "more": max(0, len(pks) - most)}


def legend_rows():
    return [{"key": key, "label": str(DOT_LABELS[key])} for key in DOT_KINDS]


def total_rows(totals):
    return [{"key": key, "label": str(TOTAL_LABELS[key]), "count": totals.get(key, 0)} for key in TOTALS]


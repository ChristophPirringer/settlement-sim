"""Daily schedules: where an inhabitant is and what they do at each hour of
one day. Pure Python, no Django; seeded randomness only.

Decided with the user (2026-12-18):

- A plan is worked out from a day number each time, never stored. The same
  day always gives the same plan; another number gives another day.
- The town's day has a kind: an ordinary day, or with some chance a rest
  day, market day, holy day or festival (day_kind). A person's own day
  ("another day" on their page) changes their choices, never the town's
  kind of day.
- First the fixed parts: sleep (by race and age), work (the opening hours
  of the workplace's business type, or the profession's own working hours,
  both rules data), then needs (meals, errands, worship), then leisure
  (company, a pastime, a drink, a night out), each with chance.
- Visits are matched in a second pass (settle_visits): a visit goes only to
  someone who is at home then, by their own plan. Being visited never
  moves the host, so the second pass changes no one else's plan.

Times are minutes from midnight. A plan is a list of blocks (start, end,
activity, where, ref) covering the whole day, in order:
- where: "home", "business" (ref: business id), "visit" (ref: the host's
  id), "streets", "market", "green", "fields" or "away".
- activity: one of ACTIVITIES; a pastime is "pastime:<what>".
"""
import hashlib
from bisect import bisect_right

from .rng import make_rng, weighted_choice

DAY = 1440
STEP = 30          # the dial on the map moves in half hours
SLOTS = DAY // STEP

# --- rules data: the keys, their meaning lives here ---------------------------------------

# Opening hours of a business type (BusinessType.hours): when customers can
# come, as (open, close) in minutes; a close past midnight runs over 1440.
OPENING = {
    "day": ((7 * 60, 18 * 60),),          # workshops
    "shop": ((8 * 60, 18 * 60),),         # shops
    "early": ((4 * 60, 12 * 60),),        # bakers, butchers, fish: from before dawn to noon
    "office": ((8 * 60, 16 * 60),),       # offices, courts, banks, schools
    "evening": ((11 * 60, 24 * 60),),     # taverns, theatres
    "night": ((19 * 60, 28 * 60),),       # vice, gambling, thieves: to four in the morning
    "always": ((0, DAY),),                # inns, watch-houses, hospitals, gates
    "temple": ((5 * 60, 21 * 60),),       # holy sites
    "fields": ((5 * 60, 19 * 60),),       # farms, mines, quarries, boats: dawn to dusk
}
HOURS = tuple(OPENING)

# Working hours (Profession.work_hours; empty: those of the workplace). The
# keys of OPENING (staff of an "always" business work in shifts) and:
# shifts (a fixed shift of three), street (out in the streets: hawkers,
# sweepers), patrol (shifts, half of it on the streets), travel (on the road
# some days), home (works at home), idle (no fixed work).
WORK_HOURS = HOURS + ("shifts", "street", "patrol", "travel", "home", "idle")

# Who a business type draws (BusinessType.customers).
CUSTOMERS = ("daily", "drink", "goods", "services", "care", "entertainment", "night", "learning", "official")

# Without a workplace, the working hours of a profession's category.
CATEGORY_HOURS = {
    "labour": "street", "farming": "fields", "service": "day", "craft": "home", "trade": "street",
    "learned": "home", "civic": "office", "martial": "patrol", "wilderness": "fields", "animal": "fields",
    "healing": "home", "religious": "temple", "magical": "home", "performance": "evening",
    "criminal": "night",
}

# --- kinds of day ------------------------------------------------------------------------

DAY_KINDS = ("ordinary", "market", "holy", "rest", "festival")
DAY_KIND_WEIGHT = {"ordinary": 64, "market": 14, "holy": 8, "rest": 11, "festival": 3}


def day_kind(seed, day, market=True, holy=True):
    """The town's kind of day. market: the town holds markets (a village
    has none); holy: it has a faith whose holy days are kept."""
    weights = dict(DAY_KIND_WEIGHT)
    if not market:
        weights["market"] = 0
    if not holy:
        weights["holy"] = 0
    return weighted_choice(make_rng(seed, "day kind", day), weights)


# --- the activities ----------------------------------------------------------------------

ACTIVITIES = (
    "sleep", "trance", "home", "meal", "work", "eat-out", "errand", "market", "worship", "service",
    "visit", "drink", "entertainment", "night-out", "meeting", "walk", "ill", "care", "festival",
    "pastime",
)
# What a pastime is: chosen by class, skills and personality (pastimes).
PASTIMES = ("study", "pray", "train", "music", "craft", "games", "garden", "read", "meditate", "wander",
            "mend", "gossip")
OUTDOORS = {"streets", "market", "green", "fields"}
INDOORS_AT_HOME = {"sleep", "trance", "home", "meal", "ill"}

# Elves trance four hours instead of sleeping eight (SRD).
TRANCE_RACES = {"elf"}
# Classes whose faith asks for daily prayer at a holy site.
DEVOUT_CLASSES = {"cleric", "paladin", "monk", "druid"}


def jitter(rng, most=30, step=5):
    """A shift of up to `most` minutes either way, in steps of five."""
    return rng.randint(-most // step, most // step) * step


class Plan:
    """A day being filled: blocks that never overlap, inside [0, DAY)."""

    def __init__(self):
        self.blocks = []   # [start, end, activity, where, ref]

    def free(self, start, end):
        """Whether [start, end) is still free (wrapping past midnight)."""
        for a, b in _split(start, end):
            if any(a < block[1] and block[0] < b for block in self.blocks):
                return False
        return True

    def add(self, start, end, activity, where="home", ref=None, force=False):
        """Put a block in, cut to the free time (or over everything with
        force). Wraps past midnight."""
        for a, b in _split(start, end):
            if force:
                self._cut(a, b)
                self.blocks.append([a, b, activity, where, ref])
                continue
            for x, y in self.gaps(a, b):
                self.blocks.append([x, y, activity, where, ref])

    def _cut(self, a, b):
        kept = []
        for block in self.blocks:
            if block[1] <= a or block[0] >= b:
                kept.append(block)
                continue
            if block[0] < a:
                kept.append([block[0], a, *block[2:]])
            if block[1] > b:
                kept.append([b, block[1], *block[2:]])
        self.blocks = kept

    def gaps(self, start=0, end=DAY, shortest=1):
        """The free stretches inside [start, end)."""
        out, at = [], start
        for block in sorted(self.blocks):
            if block[1] <= at or block[0] >= end:
                continue
            if block[0] > at:
                out.append((at, min(block[0], end)))
            at = max(at, block[1])
        if at < end:
            out.append((at, end))
        return [(a, b) for a, b in out if b - a >= shortest]

    def done(self, rest=("home", "home", None)):
        """The finished day: gaps filled with rest, neighbours of the same
        kind joined."""
        for a, b in self.gaps():
            self.blocks.append([a, b, *rest])
        joined = []
        for block in sorted(self.blocks):
            if joined and joined[-1][1] == block[0] and joined[-1][2:] == block[2:]:
                joined[-1][1] = block[1]
            else:
                joined.append(list(block))
        return [tuple(block) for block in joined]


def _split(start, end):
    """[start, end) as stretches inside one day."""
    start, end = start % DAY, end - (start - start % DAY)
    if end <= DAY:
        return [(start, end)] if end > start else []
    return [(start, DAY), (0, min(end - DAY, start))]


def is_open(hours, minute):
    """Whether a business with these opening hours (a HOURS key) is open."""
    for a, b in OPENING.get(hours, ()):
        if a <= minute < b or a <= minute + DAY < b:
            return True
    return False


def open_through(hours, start, end):
    return is_open(hours, start) and is_open(hours, end - 1)


# --- one person's day (first pass) -------------------------------------------------------

def work_hours(person):
    """The working hours a person keeps: their profession's own, else their
    workplace's opening hours, else their category's."""
    own = person.get("work_hours") or ""
    if own:
        return own
    if person.get("workplace"):
        hours = person.get("workplace_hours") or "day"
        return "shifts" if hours == "always" else hours
    if person.get("office"):
        return "office"
    category = person.get("category")
    if category:
        return CATEGORY_HOURS.get(category, "day")
    return "idle"


def _work_place(person, pattern, town):
    """Where they work: (where, ref). Out in the streets or the fields
    whatever their workplace (a crier of the town hall, the staff of a
    mine); a watchman between the watch-house and the streets (plan_day)."""
    if pattern in ("street", "travel"):
        return "streets", None
    if pattern == "fields" or (person.get("workplace") and person.get("workplace_hours") == "fields"):
        return "fields", None
    if person.get("workplace"):
        return "business", person["workplace"]
    if person.get("office"):
        return "business", person["office"]
    if pattern == "patrol":
        return "streets", None
    if pattern == "temple":
        site = _holy_site(person, town)
        return ("business", site) if site else ("home", None)
    if pattern == "evening":
        tavern = _pick(town, "drink", person, None, 20 * 60)
        return ("business", tavern) if tavern else ("streets", None)
    if pattern == "night":
        return "streets", None
    return "home", None


def _work_spans(person, pattern, rng, kind):
    """The working stretches of the day, [(start, end)], or [] for a day off."""
    owner = person.get("owner")
    shift = person["shift"]
    spans = {
        "day": [(7 * 60, 18 * 60)],
        "shop": [(8 * 60, 18 * 60)],
        "early": [(3 * 60 + 30, 12 * 60)],
        "office": [(8 * 60, 16 * 60)] if not person.get("office") or person.get("workplace") else [(9 * 60, 14 * 60)],
        "evening": [(10 * 60, 14 * 60), (17 * 60, 24 * 60)] if owner else [((10 if shift == 0 else 16) * 60,
                                                                          (18 if shift == 0 else 24) * 60)],
        "night": [(18 * 60, 28 * 60)],
        "shifts": [(7 * 60, 19 * 60)] if owner else [((6, 14, 22)[shift] * 60, (14, 22, 30)[shift] * 60)],
        "patrol": [((6, 14, 22)[shift] * 60, (14, 22, 30)[shift] * 60)],
        "temple": [(5 * 60, 12 * 60), (16 * 60, 20 * 60)],
        "fields": [(5 * 60 + 30, 18 * 60 + 30)],
        "street": [(7 * 60 + 30, 17 * 60 + 30)],
        "travel": [(7 * 60, 18 * 60)],
        "home": [(7 * 60 + 30, 17 * 60 + 30)],
    }.get(pattern, [])
    # Kinds of day: who keeps working.
    keeps = pattern in ("shifts", "patrol", "evening", "night", "temple")
    if kind in ("rest", "festival") and not keeps:
        if pattern == "fields":
            return [(5 * 60 + 30, 9 * 60)]   # the animals are fed on any day
        return []
    if kind == "holy" and not keeps:
        spans = [(max(a, 11 * 60), b) for a, b in spans if b > 11 * 60]
    # A day off now and then, fewer for owners.
    if not keeps and rng.random() < (0.05 if owner else 0.09):
        return []
    out = []
    for a, b in spans:
        a2, b2 = a + jitter(rng, 20), b + jitter(rng, 30)
        if b2 - a2 >= 60:
            out.append((a2, b2))
    return out


def plan_day(seed, day, kind, person, town):
    """The first pass of a person's day: a list of blocks, with "visit"
    blocks whose host is not chosen yet (where None).

    person: {"id", "index", "race", "age_group", "classes" (set of slugs),
    "category" (of the profession), "work_hours", "workplace" (business id),
    "workplace_hours", "owner" (owns the workplace), "office" (business id
    of an office's seat), "deity", "faith_town" (follows the town's main
    deity), "personality" (code), "alignment", "wealth" (0-1 rank),
    "perform", "craft" (has ranks), "sick", "org" (organization kind),
    "org_base" (business id), "district", "shift" (0-2)}.
    town: see Town."""
    rng = make_rng(seed, "day plan", day, person["index"])
    plan = Plan()
    group = person.get("age_group") or "adult"
    trance = person.get("race") in TRANCE_RACES

    if person.get("sick"):
        return _sick_day(plan, rng, person, town)

    pattern = work_hours(person)
    if group == "venerable" and not person.get("owner") and not person.get("office"):
        pattern = "idle"
    spans = [] if pattern == "idle" else _work_spans(person, pattern, rng, kind)
    where, ref = _work_place(person, pattern, town)
    if pattern == "travel" and spans and rng.random() < 0.35:
        where, ref = "away", None
        spans = [(5 * 60 + 30, 21 * 60)]

    # Sleep: before the first work of the day, after the last.
    sleep_for = (4 * 60 if trance else 7 * 60 + 30 + (30 if group in ("old", "venerable") else 0)) + jitter(rng, 30)
    rest = "trance" if trance else "sleep"
    if any(b > DAY for _a, b in spans):
        # Home from a night's work: sleep into the day.
        go = max(b for _a, b in spans) % DAY + 30
        plan.add(go, go + sleep_for, rest, force=True)
    elif any(a < 5 * 60 for a, _b in spans):
        # Up before dawn (bakers): early to bed.
        wake = min(a for a, _b in spans) - 45
        plan.add(wake - sleep_for, wake, rest, force=True)
    else:
        # Up with the day, earlier if work starts early; never later than
        # usual because work starts late (a holy day, a late shift).
        wake = rng.choice((6 * 60, 6 * 60 + 30, 7 * 60, 7 * 60 + 30, 8 * 60))
        if group in ("old", "venerable"):
            wake -= 30
        if spans:
            wake = min(wake, min(a for a, _b in spans) - rng.choice((45, 60, 75, 90)))
        if kind == "festival":
            wake += 30
        plan.add(wake - sleep_for, wake, rest, force=True)

    # Work.
    for a, b in spans:
        if pattern == "patrol" and where == "business":
            # Half the shift on the streets, in rounds of two hours.
            at = a
            outside = rng.random() < 0.5
            while at < b:
                end = min(b, at + 120)
                plan.add(at, end, "work", "streets" if outside else "business", None if outside else ref)
                outside = not outside
                at = end
        else:
            plan.add(a, b, "work", where, ref)

    # Market day and festival: the town turns out.
    if kind == "market" and pattern in ("street",) and spans:
        for block in plan.blocks:
            if block[2] == "work" and block[3] == "streets":
                block[3] = "market"

    _meals(plan, rng, person, town, spans, where, ref, kind)
    _worship(plan, rng, person, town, kind)
    _errands(plan, rng, person, town, kind)
    _leisure(plan, rng, person, town, kind)
    return plan.done()


def _sick_day(plan, rng, person, town):
    """In bed most of the day; perhaps to a healer in the morning."""
    wake = rng.choice((8 * 60, 9 * 60, 10 * 60))
    plan.add(wake - 10 * 60, wake, "sleep", force=True)
    plan.add(21 * 60, DAY, "sleep")
    if rng.random() < 0.4:
        healer = _pick(town, "care", person, rng, 10 * 60 + 30)
        if healer:
            plan.add(10 * 60 + 30, 11 * 60 + 30, "care", "business", healer)
    return plan.done(("ill", "home", None))


def _meals(plan, rng, person, town, spans, where, ref, kind):
    wealth = person.get("wealth", 0.5)
    single = person.get("single", False)
    # Breakfast at home on waking.
    wake = next((block[1] for block in sorted(plan.blocks) if block[2] in ("sleep", "trance")
                 and block[1] < 15 * 60), None)
    if wake is not None:
        plan.add(wake, wake + 30, "meal")
    # Midday: at work if working then, else at home or out.
    noon = 12 * 60 + jitter(rng, 30)
    if any(a <= noon and noon + 45 <= b for a, b in spans):
        plan.add(noon, noon + 45, "meal", where, ref, force=True)
    elif plan.free(noon, noon + 45):
        out = (0.1 + 0.25 * wealth + (0.15 if single else 0)) * (1.5 if kind in ("market", "festival") else 1)
        tavern = _pick(town, "drink", person, rng, noon) if rng.random() < out else None
        if tavern:
            plan.add(noon, noon + 60, "eat-out", "business", tavern)
        else:
            plan.add(noon, noon + 45, "meal")
    # Supper: the first free hour from half past five.
    for a, b in plan.gaps(17 * 60 + 30, 22 * 60, shortest=45):
        start = a + rng.choice((0, 0, 15, 30))
        out = 0.05 + 0.2 * wealth + (0.2 if single else 0)
        tavern = _pick(town, "drink", person, rng, start) if rng.random() < out else None
        if tavern:
            plan.add(start, start + 75, "eat-out", "business", tavern)
        else:
            plan.add(start, start + 60, "meal")
        break


def _holy_site(person, town):
    """A holy site of the person's deity: the nearest (own district first)."""
    deity = person.get("deity")
    sites = town.holy.get(deity) or ()
    if not sites:
        return None
    near = [s for s in sites if s[1] == person.get("district")]
    return (near or sites)[person["index"] % len(near or sites)][0]


def _worship(plan, rng, person, town, kind):
    if not person.get("deity"):
        return
    devout = bool(DEVOUT_CLASSES & person.get("classes", set())) or person.get("category") == "religious"
    if kind == "holy" and person.get("faith_town"):
        chance = 0.85
    else:
        chance = {"rest": 0.45, "festival": 0.3}.get(kind, 0.08)
        if devout:
            chance = max(chance, 0.8)
    if rng.random() >= chance:
        return
    site = _holy_site(person, town)
    if kind == "holy" and person.get("faith_town"):
        start, length, activity = 8 * 60 + rng.choice((0, 30)), 120, "service"
    else:
        start, length, activity = rng.choice((6 * 60, 6 * 60 + 30, 18 * 60, 19 * 60, 20 * 60)), 60, "worship"
    if site and plan.free(start, start + length):
        plan.add(start, start + length, activity, "business", site)
    elif plan.free(start, start + 30):
        plan.add(start, start + 30, "pastime:pray")


def _errands(plan, rng, person, town, kind):
    """Shopping and other errands in the free daytime."""
    chance = {"market": 0.75, "festival": 0.2, "rest": 0.15}.get(kind, 0.45)
    count = (1 if rng.random() < chance else 0) + (1 if rng.random() < chance * 0.3 else 0)
    gaps = [g for g in plan.gaps(7 * 60, 19 * 60, shortest=60)]
    for _k in range(count):
        if not gaps:
            return
        a, b = rng.choice(gaps)
        start = a + rng.randrange(0, max(1, (b - a - 45) // 15 + 1)) * 15
        length = rng.choice((30, 45, 60))
        if kind == "market" and town.market and rng.random() < 0.7:
            plan.add(start, start + length + 30, "market", "market")
        else:
            need = weighted_choice(rng, {"daily": 6, "goods": 1 + 2 * person.get("wealth", 0.5), "services": 1.5,
                                         "official": 0.3})
            place = _pick(town, need, person, rng, start, start + length)
            if place:
                plan.add(start, start + length, "errand", "business", place)
        gaps = [g for g in plan.gaps(7 * 60, 19 * 60, shortest=60)]


def pastimes(person):
    """{what: weight}: what this person does for themselves."""
    classes = person.get("classes", set())
    weights = {"mend": 2, "gossip": 1.5, "games": 1}
    if classes & {"wizard"}:
        weights["study"] = 6
    if classes & {"sorcerer", "bard"} or person.get("perform"):
        weights["music"] = 4
    if classes & {"fighter", "warrior", "barbarian", "paladin", "ranger"}:
        weights["train"] = 4
    if classes & {"cleric", "paladin", "adept"}:
        weights["pray"] = 3
    if classes & {"monk"}:
        weights["meditate"] = 5
    if classes & {"druid", "ranger"}:
        weights["wander"] = 4
    if person.get("craft"):
        weights["craft"] = 3
    if classes & {"aristocrat", "expert", "wizard", "cleric", "bard"}:
        weights["read"] = 2
    if person.get("category") in ("farming", "animal") or not person.get("workplace"):
        weights["garden"] = 1.5
    if (person.get("personality") or "I")[0] == "E":
        weights["gossip"] += 2
        weights["games"] += 1
    return weights


PASTIME_PLACES = {"wander": "fields", "train": "green", "gossip": "streets"}
# Leisure starts between these times; the rest of the night is spent at
# home (an elf, who trances only four hours, rests there awake).
LEISURE_FROM, LEISURE_UNTIL = 5 * 60, 23 * 60 + 30


def _leisure(plan, rng, person, town, kind):
    """Fill the waking free time with company, a pastime or going out."""
    extravert = (person.get("personality") or "I")[0] == "E"
    wealth = person.get("wealth", 0.5)
    alignment = person.get("alignment") or "N"
    org = person.get("org")
    for a, b in plan.gaps(LEISURE_FROM, LEISURE_UNTIL + 60, shortest=60):
        if _asleep_around(plan, a, b):
            continue
        at = a
        while b - at >= 60 and at <= LEISURE_UNTIL:
            length = min(b - at, rng.choice((60, 90, 120, 120, 150, 180)))
            evening = at >= 18 * 60 or at < 4 * 60
            weights = {
                "home": 3 + (0 if extravert else 2),
                "pastime": 3,
                "visit": (1.5 + (1.5 if extravert else 0)) if person.get("friends") else 0,
                "drink": (1.2 + (1.5 if extravert else 0)) if evening else 0.2,
                "walk": 0.6 if not evening else 0.2,
                "entertainment": (0.3 + wealth) if evening else 0,
                "night-out": (0.15 + (0.4 if alignment[-1] == "E" or alignment[0] == "C" else 0)) if at >= 20 * 60 else 0,
                "meeting": (0.6 if org == "criminals" else 0.35) if org and evening else 0,
                "festival": 4 if kind == "festival" and not at >= 23 * 60 else 0,
            }
            if person.get("age_group") in ("old", "venerable"):
                weights["night-out"] = 0
                weights["drink"] *= 0.5
            if DEVOUT_CLASSES & person.get("classes", set()):
                weights["night-out"] = 0
            choice = weighted_choice(rng, weights)
            if choice == "visit":
                plan.add(at, at + length, "visit", None, None)
            elif choice == "pastime":
                what = weighted_choice(rng, pastimes(person))
                plan.add(at, at + length, "pastime:" + what, PASTIME_PLACES.get(what, "home"))
            elif choice in ("drink", "entertainment", "night-out"):
                need = {"drink": "drink", "entertainment": "entertainment", "night-out": "night"}[choice]
                place = _pick(town, need, person, rng, at, at + length)
                if place:
                    plan.add(at, at + length, choice, "business", place)
                else:
                    plan.add(at, at + length, "home")
            elif choice == "walk":
                plan.add(at, at + min(length, 90), "walk", "green")
            elif choice == "meeting":
                base = person.get("org_base")
                plan.add(at, at + length, "meeting", "business" if base else "streets", base)
            elif choice == "festival":
                plan.add(at, at + length, "festival", rng.choice(("market", "green")) if town.market else "green")
            else:
                plan.add(at, at + length, "home")
            at += length


def _asleep_around(plan, a, b):
    """A gap that lies between two stretches of sleep is the middle of the
    night (an elf's trance leaves such gaps): left at home."""
    before = [block for block in plan.blocks if block[1] == a]
    after = [block for block in plan.blocks if block[0] == b]
    return any(block[2] in ("sleep", "trance") for block in before) and \
        any(block[2] in ("sleep", "trance") for block in after)


def _pick(town, need, person, rng, start, end=None):
    """A business of that kind open from start to end, own district first.
    Without rng, the same one each time."""
    end = end or start + 30
    rows = [row for row in town.customers.get(need, ()) if open_through(row[2], start % DAY, end % DAY or DAY)]
    if not rows:
        return None
    near = [row for row in rows if row[1] == person.get("district")]
    pool = near if near and (rng is None or rng.random() < 0.8) else rows
    if rng is None:
        return pool[person["index"] % len(pool)][0]
    return rng.choice(pool)[0]


class Town:
    """What the day plans need of the settlement.

    customers: {need: [(business id, district, opening hours)]} (by
    BusinessType.customers); holy: {deity id: [(business id, district)]};
    market: whether it holds markets."""

    def __init__(self, customers, holy, market):
        self.customers = customers
        self.holy = holy
        self.market = market


# --- visits (second pass) ----------------------------------------------------------------

AT_HOME = {"home", "meal", "pastime:mend", "pastime:read", "pastime:study", "pastime:craft", "pastime:games",
           "pastime:garden", "pastime:music", "pastime:pray", "pastime:meditate"}


def at_home_through(blocks, start, end):
    """Whether a plan has them at home and awake from start to end."""
    for block in blocks:
        if block[1] <= start or block[0] >= end:
            continue
        if block[3] != "home" or block[2] not in AT_HOME:
            return False
    return True


def settle_visits(seed, day_of, plans, friends):
    """Choose the host of each visit: someone among the visitor's friends
    (friends: {id: [(other id, weight)]}) who is at home through it by
    their first-pass plan. A visit nobody can receive is spent at home.
    day_of: {id: day number}. Changes plans ({id: blocks}) in place, for the
    visitors given; the hosts' plans must be there too (first pass)."""
    firsts = dict(plans)
    for pid in sorted(plans):
        blocks = firsts[pid]
        if not any(block[2] == "visit" and block[3] is None for block in blocks):
            continue
        plans[pid] = resolve_visits(seed, day_of.get(pid, 0), pid, blocks, friends.get(pid, ()), firsts)


def resolve_visits(seed, day, pid, blocks, friends, firsts):
    """One person's plan with their visits settled (see settle_visits);
    firsts: {id: first-pass plan} of at least their friends."""
    rng = make_rng(seed, "visits", day, pid)
    out = []
    for block in blocks:
        start, end, activity, where, ref = block
        if activity == "visit" and where is None:
            hosts = {other: weight for other, weight in friends
                     if other in firsts and at_home_through(firsts[other], start, end)}
            if hosts:
                out.append((start, end, "visit", "visit", weighted_choice(rng, hosts)))
                continue
            out.append((start, end, "home", "home", None))
            continue
        out.append(block)
    # Join what the change put side by side.
    joined = []
    for block in out:
        if joined and joined[-1][1] == block[0] and joined[-1][2:] == block[2:]:
            joined[-1] = (joined[-1][0], block[1], *block[2:])
        else:
            joined.append(block)
    return joined


# --- reading a plan ----------------------------------------------------------------------

def block_at(blocks, minute):
    """The index of the block running at that minute."""
    return max(0, bisect_right([block[0] for block in blocks], minute % DAY) - 1)


WALK_METRES_PER_MINUTE = 75     # 4.5 km/h
DETOUR = 1.3                    # streets are not straight lines


def walk_minutes(metres):
    """How long a walk takes, at least 3 minutes, at most an hour."""
    return max(3, min(60, round(metres * DETOUR / WALK_METRES_PER_MINUTE)))


def circle(seed, index, size):
    """A neighbourhood circle within the district: people in the same one
    know each other (a number below size)."""
    digest = hashlib.blake2b(f"{seed}:circle:{index}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big") % max(1, size)


def shift_of(seed, index):
    """A person's fixed shift (0 early, 1 late, 2 night)."""
    digest = hashlib.blake2b(f"{seed}:shift:{index}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big") % 3

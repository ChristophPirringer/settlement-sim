"""How a disease spreads through a settlement, day by day. Pure Python, no
Django; see docs/generator-design.md, "Outbreaks".

Two ways, the same settings:
- simulate(): every person for themselves, with the SRD's rules: whoever is
  exposed makes a Fortitude save, falls ill after the incubation period,
  saves again every day against the ability damage and is cured after two
  saves in a row (the disease says how many);
- simulate_districts(): for cities whose people are not generated: shares of
  each district's inhabitants, moved by the course the same rules give a
  sample of ordinary people.

Who exposes whom goes by circles (CIRCLES): the household and family by a
chance per person and day, the others by a number of people per day.
Whoever works where people come (a tavern, a baker's, a temple) meets them all
day long, and they meet whoever serves them (serving()).
"""
import re

from .rng import make_rng

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
INFECTIONS = ("contact", "inhaled", "ingested", "injury")
DAYS_MOST = 365
CHILD = {"fort": 0, "immune": None, **{ability: 8 for ability in ABILITIES}}  # project decision: no scores of their own

# Chances in percent per person and day.
CLOSE_CIRCLES = ("household", "family")
# People exposed per infectious person and day.
OPEN_CIRCLES = ("work", "visits", "district", "town")
CIRCLES = CLOSE_CIRCLES + OPEN_CIRCLES
# How a disease of each kind usually goes round (project decision).
SPREAD = {
    "inhaled": {"household": 30, "family": 4, "work": 0.3, "visits": 0.18, "district": 0.2, "town": 0.04},
    "contact": {"household": 30, "family": 5, "work": 0.3, "visits": 0.18, "district": 0.15, "town": 0.03},
    "ingested": {"household": 12, "family": 1, "work": 0.05, "visits": 0.06, "district": 0.05, "town": 0.01},
    "injury": {"household": 6, "family": 0.5, "work": 0.1, "visits": 0.04, "district": 0.2, "town": 0.02},
}
# Places people visit (project decisions): how many of the people a visitor
# meets there are its staff, how many times as many people the staff meet as a
# visitor does (at most), and how much more they pass on through what they sell
# if it is food or drink and the disease is ingested.
SERVED, BUSIEST, FOOD = 0.3, 8, 2
# The same for a city's averages: x the visits, for what the staff pass on.
STAFFED, STAFFED_FOOD = 1.4, 1.7
# Measures and the day they begin (None: never).
MEASURES = ("sick_home", "close_visits", "close_districts", "care", "magic")
PATIENTS = 6          # one healer looks after so many (SRD Heal: long-term care)
HEAL_BONUS = 6        # an ordinary healer's Heal check: ranks, Wisdom, healer's kit
STAYS_HOME = 0.9      # of the sick, once they are told to
CITY_MAGIC = 4000     # inhabitants per daily remove disease where nobody is generated
SAMPLE = 600          # ordinary people whose course stands for a city's


def circles(people):
    """{circle: {household, workplace, place or district: [indexes]}}."""
    pools = {"household": {}, "work": {}, "visits": {}, "district": {}}
    for index in sorted(people):
        person = people[index]
        for circle in ("household", "work", "district"):
            if person[circle] is not None:
                pools[circle].setdefault(person[circle], []).append(index)
        for place in person["visits"]:
            pools["visits"].setdefault(place, []).append(index)
    return pools


def serving(people, pools):
    """{workplace people visit: how many times as many of them each of its
    staff meets in a day as a visitor meets others}. It comes from the same
    meetings: every visitor is served by someone."""
    there = {place: sum(1 / len(people[i]["visits"]) for i in pool) for place, pool in pools["visits"].items()}
    return {place: min(BUSIEST, SERVED * there[place] / len(pools["work"][place]))
            for place in there if place in pools["work"]}


def met_there(rng, pools, place):
    """Those among whom a visitor of a place meets someone: staff or visitors."""
    staff = pools["work"].get(place)
    return staff if staff and rng.random() < SERVED else pools["visits"][place]


def usual_measures(values, tags, districts, healers, casters):
    """The day a town like this begins each measure, None for never (project
    decision). values: the sliders as the generator uses them; tags: its
    conditions; districts: how many it has; healers, casters: whether it has
    healers and anyone who can cast remove disease.

    A developed town notices sooner, and one that has the plague at once. It
    takes guards to keep people at home and more of them to close districts;
    a town that lives by trade closes its inns late."""
    noticed = 3 if "plague" in tags else 12 - values["development"] / 12.5
    guards = values["militarization"]
    order = (guards + values["development"]) / 2
    days = {
        "care": noticed + 2 - values["religiosity"] / 50 if healers else None,
        "magic": noticed + 6 - (values["religiosity"] + values["magic"]) / 50 if casters else None,
        "sick_home": noticed + 8 - order / 20,
        "close_visits": noticed + 16 - order / 10 + values["trade_access"] / 12.5 if order >= 35 else None,
        "close_districts": noticed + 28 - guards / 6 if guards >= 60 and districts > 1 else None,
    }
    return {name: None if days[name] is None else max(1, round(days[name])) for name in MEASURES}


DICE = re.compile(r"^(?:(\d{1,2})d(\d{1,3})([+-]\d{1,3})?|(\d{1,3}))$")


def parse_dice(text):
    """"1d4+1" as (count, sides, bonus); "2" as (0, 0, 2). ValueError."""
    found = DICE.match(str(text).replace(" ", "").lower())
    if not found or (found.group(1) and not (int(found.group(1)) and int(found.group(2)))):
        raise ValueError(f"Not dice: {text!r}")
    if found.group(4):
        return 0, 0, int(found.group(4))
    return int(found.group(1)), int(found.group(2)), int(found.group(3) or 0)


def parse_damage(text):
    """"1d3 Dex, 1d3 Con" as [("dex", (1, 3, 0)), ("con", (1, 3, 0))]."""
    parts = []
    for piece in str(text).split(","):
        if not piece.strip():
            continue
        dice, _space, ability = piece.strip().rpartition(" ")
        if ability.lower()[:3] not in ABILITIES:
            raise ValueError(f"Not an ability: {ability!r}")
        parts.append((ability.lower()[:3], parse_dice(dice)))
    return parts


def validate_disease(row):
    """Raise ValueError if the numbers of a disease make no sense."""
    parse_damage(row["damage"])
    parse_dice(row["incubation"])
    if row["infection"] not in INFECTIONS:
        raise ValueError(f"Unknown infection: {row['infection']!r}")


def roll(rng, dice):
    count, sides, bonus = dice
    return max(0, sum(int(rng.random() * sides) + 1 for _k in range(count)) + bonus)


def _amount(rng, mean):
    """A whole number whose average is the mean."""
    whole = int(mean)
    return whole + (rng.random() < mean - whole)


class _Disease:
    def __init__(self, row):
        self.dc, self.damage = row["dc"], parse_damage(row["damage"])
        self.incubation = parse_dice(row["incubation"])
        self.saves = row["saves_to_recover"]  # 0: saves do not cure it
        self.magical, self.early = row["magical"], row["contagious_early"]
        self.ingested = row["infection"] == "ingested"


def fortitude(person, con_damage=0):
    return person["fort"] + (person["con"] - con_damage) // 2 - 5


def is_immune(person, disease):
    """immune: None, "disease" (not to magical ones) or "all"."""
    return person["immune"] == "all" or (person["immune"] == "disease" and not disease.magical)


def saves(rng, total, dc):
    """A saving throw: 1 always fails, 20 always succeeds."""
    throw = int(rng.random() * 20) + 1
    return throw == 20 or (throw > 1 and throw + total >= dc)


class _Case:
    """One infected person. The days: caught, ill (the first damage), down
    (an ability at 0: helpless), end (cured or dead)."""

    __slots__ = ("index", "caught", "source", "circle", "ill", "down", "end", "fate", "row", "taken", "obeys")

    def __init__(self, index, caught, source, circle, ill, obeys=True):
        self.index, self.caught, self.source, self.circle, self.ill = index, caught, source, circle, ill
        self.down = self.end = self.fate = None
        self.row, self.taken, self.obeys = 0, {}, obeys  # obeys: stays at home when told to

    def day(self, rng, person, disease, day, weak_die, cared):
        """One day of the illness. True when it ends."""
        if day > self.ill:
            total = fortitude(person, self.taken.get("con", 0))
            good = saves(rng, total, disease.dc)
            if not good and cared:  # the better of their own save and the healer's check
                good = int(rng.random() * 20) + 1 + HEAL_BONUS >= disease.dc
            self.row = self.row + 1 if good else 0
            if disease.saves and self.row >= disease.saves:
                self.end, self.fate = day, "recovered"
                return True
            if good:
                return self._weak(rng, day, weak_die)
        for ability, dice in disease.damage:
            self.taken[ability] = self.taken.get(ability, 0) + roll(rng, dice)
            if self.taken[ability] >= person[ability]:
                if ability == "con":
                    self.end, self.fate = day, "dead"
                    return True
                if self.down is None:
                    self.down = day
        return self._weak(rng, day, weak_die)

    def _weak(self, rng, day, weak_die):
        """The helpless may die of thirst, cold and neglect (weak_die)."""
        if self.down is not None and day > self.down and rng.random() < weak_die:
            self.end, self.fate = day, "dead"
            return True
        return False

    def event(self):
        return [self.index, self.caught, self.source, self.circle, self.ill, self.down, self.end, self.fate]


def simulate(seed, people, disease, settings, start, food=frozenset()):
    """people: {index: {"fort" (base save and bonuses, without Constitution),
    the six abilities, "immune", "household", "family" [indexes living
    elsewhere], "work", "visits" [places], "district", "healer" (bool),
    "magic" (remove disease per day)}}. disease: the fields of rules.Disease.
    settings: {"days", "spread": {circle: number}, "weak_die" (percent a day),
    "measures": {name: day or None}, "source_days", "source_people", and
    optionally "healers" and "casters": how many of them help (None: all)}.
    start: {"person": index} or {"place": key, "pool": [indexes]} (those who
    pass by the corpse, the well or through the business). food: the places
    that sell food or drink. A place in "visits" and in "work" has staff.

    Returns {"days": number of days shown, "events": [[index, day caught,
    source index or None, circle, day ill, day helpless or None, day it ended
    or None, "recovered", "dead" or None]], "exposed": exposures in all}."""
    rng = make_rng(seed, "plague")
    ill = _Disease(disease)
    days, spread = min(settings["days"], DAYS_MOST), settings["spread"]
    weak_die = settings["weak_die"] / 100
    begins = {name: day if day is not None else DAYS_MOST + 1 for name, day in settings["measures"].items()}
    pools = circles(people)
    served = serving(people, pools)
    if ill.ingested:
        served = {place: times * FOOD if place in food else times for place, times in served.items()}
    everyone = sorted(people)
    cases, active = {}, []  # both in the order of infection
    exposed = 0

    def expose(index, day, source, circle, certain=False):
        """Whoever is exposed saves once; a success keeps it off this time."""
        nonlocal exposed
        exposed += 1
        if index in cases:
            return
        person = people[index]
        if not certain and (is_immune(person, ill) or saves(rng, fortitude(person), ill.dc)):
            return
        cases[index] = _Case(index, day, source, circle, day + max(1, roll(rng, ill.incubation)),
                             rng.random() < STAYS_HOME)
        active.append(cases[index])

    if "person" in start:
        expose(start["person"], 0, None, "start", certain=True)
    last = 0
    for day in range(days + 1):
        last = day
        feeding = "pool" in start and day < settings["source_days"]
        if feeding and start["pool"]:
            for _k in range(_amount(rng, settings["source_people"])):
                expose(start["pool"][int(rng.random() * len(start["pool"]))], day, None, "start")
        if not active and not feeding:
            break
        # Healers on their feet today, and the slots of those who cast.
        able, casting = 0, []
        for index in (everyone if day >= min(begins["care"], begins["magic"]) else ()):
            person = people[index]
            if not (person["healer"] or person["magic"]):
                continue
            case = cases.get(index)
            if case is None or case.fate == "recovered" or (case.fate is None and day < case.ill):
                able += person["healer"] and day >= begins["care"]
                if day >= begins["magic"] and person["magic"]:
                    casting.append(person["magic"])
        # No more of them than the town calls on; the most able casters first.
        most = settings.get("healers")
        hands = PATIENTS * (able if most is None else min(able, most))
        slots = sum(_amount(rng, magic) for magic in sorted(casting, reverse=True)[:settings.get("casters")])
        today = active[:]
        active.clear()  # those who are caught today join it through expose()
        for case in today:
            person = people[case.index]
            if day >= case.ill:
                if slots:  # cured before the day's save
                    slots -= 1
                    case.end, case.fate = day, "recovered"
                    continue
                cared = hands > 0
                hands -= cared
                if case.day(rng, person, ill, day, weak_die, cared):
                    continue
            active.append(case)
            if day >= case.ill or (ill.early and day > case.caught):
                _meet(rng, case, day, person, people, pools, served, everyone, spread, begins, expose)
    return {"days": last, "events": [case.event() for case in cases.values()], "exposed": exposed}


def _meet(rng, case, day, person, people, pools, served, everyone, spread, begins, expose):
    """Whom a contagious person exposes on one day."""
    for other in pools["household"].get(person["household"], ()):
        if other != case.index and rng.random() * 100 < spread["household"]:
            expose(other, day, case.index, "household")
    if case.down is not None or (day >= begins["sick_home"] and case.obeys):
        return  # in bed, or told to stay at home
    shut = day >= begins["close_districts"]

    def meets(pool, number, circle):
        for _k in range(_amount(rng, number)):
            other = pool[int(rng.random() * len(pool))]
            if other != case.index and not (shut and people[other]["district"] != person["district"]):
                expose(other, day, case.index, circle)

    for other in person["family"]:
        if rng.random() * 100 < spread["family"] and not (shut and people[other]["district"] != person["district"]):
            expose(other, day, case.index, "family")
    if person["work"] is not None:
        meets(pools["work"][person["work"]], spread["work"], "work")
    if day < begins["close_visits"]:
        if person["visits"]:
            place = person["visits"][int(rng.random() * len(person["visits"]))]
            meets(met_there(rng, pools, place), spread["visits"], "visits")
        if person["work"] in served:  # those who come to them
            meets(pools["visits"][person["work"]], spread["visits"] * served[person["work"]], "visits")
    if person["district"] is not None:
        meets(pools["district"][person["district"]], spread["district"], "district")
    meets(everyone, spread["town"], "town")


# --- What the pages show -------------------------------------------------------------
STATES = ("incubating", "ill", "helpless", "recovered", "dead")


def state_on(event, day):
    """The state of the person of an event on a day; None: not yet caught."""
    _index, caught, _source, _circle, ill, down, end, fate = event
    if day < caught:
        return None
    if end is not None and day >= end:
        return fate
    if down is not None and day >= down:
        return "helpless"
    return "ill" if day >= ill else "incubating"


def steps(event):
    """[[day, number of the state in STATES]]: when the person of an event
    changed state."""
    _index, caught, _source, _circle, ill, down, end, fate = event
    rows = [[caught, 0]] + ([[ill, 1]] if end is None or ill < end else [])
    rows += [[down, 2]] if down is not None and down != end else []
    return rows + ([[end, STATES.index(fate)]] if fate else [])


def daily_counts(events, days, district_of, steps=steps):
    """{district number or None: [[how many are in each of the five states] of
    each day]}. district_of: {index: number}; steps: that of the kind of
    outbreak (engine/cult.py has its own)."""
    change = {}
    for event in events:
        rows = change.setdefault(district_of.get(event[0]), [[0] * 5 for _k in range(days + 1)])
        before = None
        for day, state in steps(event):
            if day > days:
                break
            rows[day][state] += 1
            if before is not None:
                rows[day][before] -= 1
            before = state
    for rows in change.values():
        for day in range(1, days + 1):
            rows[day] = [now + was for now, was in zip(rows[day], rows[day - 1])]
    return change


# --- Cities without generated people ---------------------------------------------------
HOUSEMATES, RELATIVES, HOME_SHARE = 1.5, 3, 0.5  # averages of generated towns; share of work and visits in one's own district


def _profiles(rng, disease, weak_die, cared, days):
    """The course of SAMPLE ordinary people: {"fails": share whose first save
    fails, "in": [share in each of STATES so many days after infection]}."""
    shares, fails = [[0] * 5 for _k in range(days + 1)], 0.0
    for _k in range(SAMPLE):
        person = {"fort": 0, "immune": None, **{a: sum(int(rng.random() * 6) + 1 for _d in range(3)) for a in ABILITIES}}
        needed = disease.dc - fortitude(person)
        fails += min(19, max(1, needed - 1)) / 20
        case = _Case(0, 0, None, "", max(1, roll(rng, disease.incubation)))
        for day in range(case.ill, days + 1):
            if case.day(rng, person, disease, day, weak_die, cared):
                break
        for day in range(days + 1):
            shares[day][STATES.index(state_on(case.event(), day))] += 1
    return {"fails": fails / SAMPLE, "in": [[n / SAMPLE for n in row] for row in shares]}


def simulate_districts(seed, districts, disease, settings, start):
    """districts: {number: inhabitants}; start: the number of the district
    where people are exposed for "source_days". Returns {"days", "districts":
    as daily_counts, "events": [], "exposed": 0}. Everything is an average:
    the numbers are rounded only for showing."""
    rng = make_rng(seed, "plague of districts")
    ill = _Disease(disease)
    days, spread = min(settings["days"], DAYS_MOST), settings["spread"]
    begins = {name: day if day is not None else DAYS_MOST + 1 for name, day in settings["measures"].items()}
    weak_die = settings["weak_die"] / 100
    profiles = [_profiles(rng, ill, weak_die, cared, days) for cared in (False, True)]
    fails = profiles[0]["fails"]
    town = sum(districts.values())
    # Within a household everyone is reached once, so its infections follow
    # the chance that a housemate is caught by a given day.
    kernels = []
    for profile in profiles:
        kernel, free = [], 1.0
        for row in profile["in"]:
            after = free * (1 - spread["household"] / 100 * fails * (row[1] + row[2] + (row[0] if ill.early else 0)))
            kernel.append(HOUSEMATES * (free - after))
            free = after
        kernels.append(kernel)
    number = sorted(districts)
    cohorts = {n: [] for n in number}  # [day, people, with care?]
    open_ = {n: float(districts[n]) for n in number}
    ended = {n: [0.0, 0.0] for n in number}
    result = {n: [] for n in number}
    last = 0
    for day in range(days + 1):
        last = day
        sick = {}
        for n in number:
            now = [0.0, 0.0, 0.0]
            kept = []
            for cohort in cohorts[n]:
                born, people, care = cohort
                row, before = profiles[care]["in"][day - born], profiles[care]["in"][day - born - 1]
                ended[n][0] += people * (row[3] - before[3])
                ended[n][1] += people * (row[4] - before[4])
                for k in range(3):
                    now[k] += people * row[k]
                if sum(row[:3]) > 0.002:
                    kept.append(cohort)
                else:
                    ended[n][0] += people * sum(row[:3])
            cohorts[n] = kept
            sick[n] = now
        if day >= begins["magic"]:
            need = sum(row[1] + row[2] for row in sick.values())
            share = min(1.0, town / CITY_MAGIC / need) if need else 0
            for n in number:
                for cohort in cohorts[n]:
                    row = profiles[cohort[2]]["in"][day - cohort[0]]
                    healed = cohort[1] * share * (row[1] + row[2]) / max(1e-9, sum(row[:3]))
                    ended[n][0] += healed * sum(row[:3])
                    cohort[1] -= healed
                sick[n] = [sick[n][0], *[v * (1 - share) for v in sick[n][1:]]]
        walking = {n: row[1] + (row[0] if ill.early else 0) for n, row in sick.items()}
        if day >= begins["sick_home"]:
            walking = {n: value * (1 - STAYS_HOME) for n, value in walking.items()}
        both = spread["work"] + (spread["visits"] * (STAFFED_FOOD if ill.ingested else STAFFED) if day < begins["close_visits"] else 0)
        far = spread["town"] + both * (1 - HOME_SHARE) + RELATIVES * spread["family"] / 100
        shared = 0 if day >= begins["close_districts"] else sum(walking.values()) * far / max(1, town)
        for n in number:
            exposures = walking[n] * (spread["district"] + both * HOME_SHARE) + shared * districts[n]
            if n == start and day < settings["source_days"]:
                exposures += settings["source_people"]
            at_home = sum(people * kernels[care][day - born] for born, people, care in cohorts[n])
            new = min(open_[n], (exposures * fails + at_home) * open_[n] / max(1, districts[n]))
            if new > 1e-6:
                cohorts[n].append([day, new, int(day >= begins["care"])])
                open_[n] -= new
                sick[n][0] += new
            result[n].append([round(v) for v in (*sick[n], *ended[n])])
        if day >= settings["source_days"] and sum(sum(row) for row in sick.values()) < 0.5:
            break
    return {"days": last, "events": [], "districts": result, "exposed": 0}

"""How a cult grows in a settlement, week by week. Pure Python, no Django; see
docs/generator-design.md, "Outbreaks".

Members approach those they know. Whoever is approached makes a Will save
against the leader's DC, easier or harder by who they are (openness): a
failure makes them curious. The curious save again every week: a failure makes
them members, two successes in a row end it. Members may become fanatics or
leave; fanatics stay. Whoever turns a cult down may report it; after enough
reports it is discovered, and the town's measures count from there.
"""
from .plague import STAFFED, _amount, circles, met_there, saves, serving
from .rng import make_rng

WEEKS_MOST = 52
STATES = ("curious", "member", "fanatic", "left", "arrested")
CURIOUS, MEMBER, FANATIC, LEFT, ARRESTED = range(5)
CLOSE_CIRCLES = ("household", "family", "friends")        # percent per member, person and week
OPEN_CIRCLES = ("work", "visits", "district", "town")     # people approached per member and week
CIRCLES = CLOSE_CIRCLES + OPEN_CIRCLES
# All numbers below are project decisions.
SPREAD = {"household": 15, "family": 8, "friends": 10, "work": 0.25, "visits": 0.16, "district": 0.08, "town": 0.02}
MEASURES = ("arrests", "sermons", "close_visits")  # weeks after the discovery, None: never
OUTSIDER_DC = 15       # a travelling preacher: 5th level, Charisma 16
REPORT = 0.04          # chance that someone who refuses tells the watch
REPORTS_NEEDED = 3     # before the watch believes it; more in a city (reports_needed)
TOWN = 8000            # inhabitants the numbers here were tuned on
HIDING = 0.4           # of the approaches beyond family and friends, once discovered
SERMONS = 2            # on the saves of those who hear the temples preach against it
HEADLESS = 4           # off the DC once the leader is arrested
PATIENCE = 4           # weeks as a member before one may become a fanatic
SOUGHT = 0.5           # how often a member looks for someone who serves customers, where there is one
LEAVING = 5            # a member leaves who beats the DC by so much

AXES = {"L": 0, "N": 1, "C": 2, "G": 0, "E": 2}


def alignment_steps(one, other):
    """How many steps two alignments are apart, 0 to 4."""
    def axes(alignment):
        return (1, 1) if alignment in ("", "N", None) else (AXES[alignment[0]], AXES[alignment[1]])
    a, b = axes(one), axes(other)
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def openness(person, cult):
    """The modifier on a person's Will saves against a cult: below 0 for those
    who are open to it."""
    bonus = {0: -2, 1: 0, 2: 2, 3: 4, 4: 6}[alignment_steps(person["alignment"], cult["alignment"])]
    if person["deity"]:
        bonus += -4 if person["deity"] == cult["deity"] else 2 if person["devout"] else 1
    bonus -= 2 * person["poor"] + 2 * person["bereaved"]
    code = person["personality"] or "    "
    return bonus - (code[1] == "N") + (code[1] == "S") - (code[2] == "F") + (code[2] == "T")


def report_chance(person, cult, secrecy):
    """That someone who refused goes to the watch. secrecy: 0 to 100."""
    chance = REPORT * 2 * (1 - secrecy / 100)
    alignment = person["alignment"] or "N"
    chance *= 1.5 if alignment[0] == "L" else 0.5 if alignment[0] == "C" else 1
    if cult["alignment"][-1:] == "E":
        return chance * (2 if alignment[-1] == "G" else 0.4 if alignment[-1] == "E" else 1)
    return chance * (0.3 if cult["alignment"][-1:] == "G" else 0.6)


def reports_needed(people):
    """How many reports it takes: in a larger city they are lost among others."""
    return REPORTS_NEEDED * max(1, (people / TOWN) ** 0.5)


def leader_dc(person):
    """SRD: 10 + half the level + Charisma modifier."""
    return 10 + person["level"] // 2 + person["cha"] // 2 - 5


def simulate(seed, people, cult, settings, start, friends=lambda index: ()):
    """people: adults only, {index: {"will" (with Wisdom), "cha", "level",
    "alignment", "deity", "devout", "poor", "bereaved", "personality",
    "household", "family", "work", "visits", "district"}}. cult: {"alignment",
    "deity"}. settings: {"weeks", "dc" (None: the leader's), "secrecy",
    "spread", "watch" (people the watch can look into per week), "measures":
    {name: weeks after the discovery or None}, "source_days" (weeks),
    "source_people", and optionally "hearing": the share of the people whom
    the sermons reach}. start: {"person": index} (the leader) or {"pool":
    [indexes]} (a preacher from elsewhere). friends(index): those who are
    friends of a person.

    Returns {"days": weeks shown, "events": [[index, week, source or None,
    circle, [[week, state] ...]]], "discovered": week or None}."""
    rng = make_rng(seed, "cult")
    weeks, spread, secrecy = min(settings["weeks"], WEEKS_MOST), settings["spread"], settings["secrecy"]
    leader = start.get("person")
    dc = settings["dc"] or (leader_dc(people[leader]) if leader is not None else OUTSIDER_DC)
    pools = circles(people)
    served = serving(people, pools)
    everyone = sorted(people)
    stubborn, state, since, row, events = {}, {}, {}, {}, {}
    reports, discovered, needed = 0, None, reports_needed(len(people))
    resist, hears, hearing = {}, {}, settings.get("hearing", 1)

    def save(index, against):
        if index not in resist:
            resist[index] = people[index]["will"] + openness(people[index], cult)
        if preached and index not in hears:
            hears[index] = hearing >= 1 or rng.random() < hearing
        return saves(rng, resist[index] + stubborn.get(index, 0) + (preached if hears.get(index) else 0), against)

    def enter(index, week, new):
        state[index], since[index], row[index] = new, week, 0
        steps = events[index][4]
        if steps and steps[-1][0] == week:
            steps[-1][1] = new
        else:
            steps.append([week, new])

    def refuse(index):
        nonlocal reports
        if rng.random() < report_chance(people[index], cult, secrecy):
            reports += 1

    def approach(index, week, source, circle):
        if index in state:
            return
        if save(index, dc):
            stubborn[index] = stubborn.get(index, 0) + 2  # harder the next time
            refuse(index)
            return
        events[index] = [index, week, source, circle, []]
        enter(index, week, CURIOUS)

    preached = 0
    if leader is not None:
        events[leader] = [leader, 0, None, "start", []]
        enter(leader, 0, FANATIC)
    last = 0
    for week in range(weeks + 1):
        last = week
        if discovered is None and reports >= needed:
            discovered = week
        begun = {name for name, delay in settings["measures"].items()
                 if discovered is not None and delay is not None and week >= discovered + delay}
        preached = SERMONS if "sermons" in begun and hearing else 0
        if "pool" in start and week < settings["source_days"] and discovered is None:
            for _k in range(_amount(rng, settings["source_people"]) if start["pool"] else 0):
                approach(start["pool"][int(rng.random() * len(start["pool"]))], week, None, "start")
        faithful = [i for i, s in state.items() if s in (MEMBER, FANATIC)]
        if "arrests" in begun and faithful:
            for _k in range(_amount(rng, settings["watch"])):
                found = faithful[int(rng.random() * len(faithful))]
                if state[found] != ARRESTED and rng.random() < (0.2 if state[found] == FANATIC else 0.3):
                    enter(found, week, ARRESTED)
                    if found == leader:
                        dc = max(5, dc - HEADLESS)
            faithful = [i for i in faithful if state[i] != ARRESTED]
        # Those who were already touched; week 0 is the first approach.
        for index in [i for i, s in state.items() if s in (CURIOUS, MEMBER) and since[i] < week]:
            if state[index] == CURIOUS:
                if not save(index, dc):
                    enter(index, week, MEMBER)
                else:
                    row[index] += 1
                    if row[index] >= 2:
                        enter(index, week, LEFT)
                        refuse(index)
            elif save(index, dc + LEAVING):
                enter(index, week, LEFT)
                refuse(index)
            elif week - since[index] >= PATIENCE and not save(index, dc):
                enter(index, week, FANATIC)
        if not faithful and not any(s == CURIOUS for s in state.values()) and not (
                "pool" in start and week < settings["source_days"] and discovered is None):
            break
        open_ = (1 - 0.6 * secrecy / 100) * (HIDING if discovered is not None else 1)
        for index in faithful:
            if state[index] in (MEMBER, FANATIC):
                _recruit(rng, index, week, people, pools, served, everyone, spread, open_, "close_visits" in begun,
                         approach, friends)
    return {"days": last, "events": list(events.values()), "discovered": discovered}


def _recruit(rng, index, week, people, pools, served, everyone, spread, open_, shut, approach, friends):
    """Whom one member approaches in a week."""
    person = people[index]
    for circle, others in (("household", pools["household"].get(person["household"], ())), ("family", person["family"]),
                           ("friends", friends(index) if spread["friends"] else ())):
        for other in others:
            if other != index and other in people and rng.random() * 100 < spread[circle]:
                approach(other, week, index, circle)

    def meets(pool, circle, times=1):
        for _k in range(_amount(rng, spread[circle] * open_ * times)):
            other = pool[int(rng.random() * len(pool))]
            # Whoever serves customers reaches many: they are worth a second look.
            if people[other]["work"] not in served and rng.random() < SOUGHT:
                second = pool[int(rng.random() * len(pool))]
                if people[second]["work"] in served:
                    other = second
            if other != index:
                approach(other, week, index, circle)

    if person["work"] is not None:
        meets(pools["work"][person["work"]], "work")
    if not shut:
        if person["visits"]:
            meets(met_there(rng, pools, person["visits"][int(rng.random() * len(person["visits"]))]), "visits")
        if person["work"] in served:  # those who come to them
            meets(pools["visits"][person["work"]], "visits", served[person["work"]])
    if person["district"] is not None:
        meets(pools["district"][person["district"]], "district")
    meets(everyone, "town")


def steps(event):
    """[[week, number of the state in STATES]] of an event."""
    return event[4]


def usual_measures(values, tags, temples=True):
    """Weeks after the discovery a town like this begins each measure, None for
    never. values and tags as in engine/plague.py usual_measures; temples:
    whether it has any."""
    order = (values["militarization"] + values["development"]) / 2
    late = -1 if "holy-city" in tags else 0
    return {
        "arrests": max(0, round(4 - order / 20)) if order >= 20 else None,
        "sermons": max(0, round(4 - values["religiosity"] / 25) + late) if temples and values["religiosity"] >= 20 else None,
        "close_visits": max(1, round(8 - order / 20)) if order >= 60 else None}


def watch_strength(people, militarization):
    """Suspects the watch can look into per week. A larger watch has more else
    to do, so this grows only with the root of the population."""
    return round(max(0.5, 10 * (people / TOWN) ** 0.5 * (0.4 + militarization / 80)), 1)


# --- Cities without generated people ---------------------------------------------------
def _averages(cult, dc, secrecy):
    """(chance that an ordinary person fails at the DC, the same at DC +
    LEAVING, chance that one who refuses reports it), over all alignments and
    Wisdom 10."""
    fail = fail_leaving = told = weight = 0.0
    for alignment in ("LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"):
        person = {"alignment": alignment, "deity": "another", "devout": False, "poor": 0.4, "bereaved": 0.1, "personality": ""}
        needed = dc - openness(person, cult)
        fail += min(19, max(1, needed - 1)) / 20
        fail_leaving += min(19, max(1, needed + LEAVING - 1)) / 20
        told += report_chance(person, cult, secrecy)
        weight += 1
    return fail / weight, fail_leaving / weight, told / weight


def simulate_districts(districts, cult, settings, start):
    """Averages for each district, as engine/plague.py simulate_districts; a
    preacher from elsewhere starts it in the district `start`."""
    weeks, spread, secrecy = min(settings["weeks"], WEEKS_MOST), settings["spread"], settings["secrecy"]
    dc, town = settings["dc"] or OUTSIDER_DC, max(1, sum(districts.values()))
    now = {n: [0.0] * 5 for n in districts}
    fresh = {n: float(size) for n, size in districts.items()}
    result = {n: [] for n in districts}
    reports, discovered, last = 0.0, None, 0
    # Average numbers of housemates, relatives and friends in generated towns;
    # those of a member are soon approached, so a third of them count.
    near = (0.9 * spread["household"] + 3 * spread["family"] + 4 * spread["friends"]) / 100 / 3
    for week in range(weeks + 1):
        last = week
        if discovered is None and reports >= reports_needed(town):
            discovered = week
        begun = {name for name, delay in settings["measures"].items()
                 if discovered is not None and delay is not None and week >= discovered + delay}
        fails, leaving, told = _averages(cult, dc - (SERMONS * settings.get("hearing", 1) if "sermons" in begun else 0), secrecy)
        open_ = (1 - 0.6 * secrecy / 100) * (HIDING if discovered is not None else 1)
        faithful = {n: row[MEMBER] + row[FANATIC] for n, row in now.items()}
        everywhere = sum(faithful.values())
        caught = min(1.0, settings["watch"] * 0.25 / everywhere) if "arrests" in begun and everywhere else 0
        both = spread["work"] + (0 if "close_visits" in begun else spread["visits"] * STAFFED)
        local = near + open_ * (spread["district"] + 0.5 * both)
        far = open_ * (spread["town"] + 0.5 * both)
        for n, row in now.items():
            approached = faithful[n] * local + everywhere * far * districts[n] / town
            if n == start and week < settings["source_days"] and discovered is None:
                approached += settings["source_people"]
            approached *= fresh[n] / max(1, districts[n])
            new = min(fresh[n], approached * fails)
            joined, bored = row[CURIOUS] * fails, row[CURIOUS] * (1 - fails) * 0.5
            gone, sworn = row[MEMBER] * (1 - leaving), row[MEMBER] * leaving * fails / PATIENCE
            held = [(row[k] - out) * caught for k, out in ((MEMBER, gone + sworn), (FANATIC, 0))]
            reports += (approached - new + bored + gone) * told
            fresh[n] -= new
            row[CURIOUS] += new - joined - bored
            row[MEMBER] += joined - gone - sworn - held[0]
            row[FANATIC] += sworn - held[1]
            row[LEFT] += bored + gone
            row[ARRESTED] += sum(held)
            result[n].append([round(v) for v in row])
        if week >= settings["source_days"] and sum(sum(row[:3]) for row in now.values()) < 0.5:
            break
    return {"days": last, "events": [], "districts": result, "discovered": discovered}

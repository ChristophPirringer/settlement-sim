"""Households and where they live (districts step 3).

Pure Python with seeded randomness; no Django. Only for generated people
(world/generation.py); the districts themselves come from
engine/districts.py. docs/generator-design.md, "Districts", "Inhabitants".

1. Households (form_households): a married couple and their children living
   here; a widowed inhabitant joins the household of a married grown child
   here with WIDOW_JOINS; everyone else lives alone. Courting couples keep
   two households.
2. Places (place_households): business owners live at their business
   (shop-houses); staff mostly in their workplace's district or a
   neighbouring one; everyone else, household by household in seeded order,
   where wealth, race and room fit best. District wealth only sorts people:
   it never changes their wealth (decided with the user).
"""
import math

from engine.districts import quarter_share
from engine.rng import make_rng, weighted_choice

WIDOW_JOINS = 0.6           # a widowed parent moves in with a married child here
STAFF_SAME = 0.6            # staff live in their workplace's district ...
STAFF_NEIGHBOUR = 0.3       # ... or a neighbouring one; otherwise like everyone else
WEALTH_NOISE = 0.15         # gauss noise on a household's wealth rank (0-1)
WEALTH_WIDTH = 0.2          # fit = exp(-(gap / this)^2)
WEALTH_FLOOR = 0.02         # so a full district elsewhere never leaves nowhere to go
RACE_POWER = 2.0            # x(local share of the race / its share in town) ** (this x s/100)
STAFF_SEGREGATION = 0.6     # segregation loosens the tie to the workplace: x(1 - this x s/100)
QUARTER_PULL = 4.0          # own racial quarter: x(1 + this x s/100)
QUARTER_PUSH = 0.9          # another race's quarter: x(1 - this x s/100)
ENCLAVE_PRIOR = 100         # adults of the town mix assumed in each district


def form_households(residents, spouse, parents, children_here, widowed, rng):
    """Households: [[member indexes]], the inhabitants first.

    residents: inhabitant indexes; spouse: {index: married spouse index}
    (inhabitants only); parents: {index: [parent indexes]} (inhabitants
    only); children_here: {parent index: [light-record child indexes]};
    widowed: the widowed inhabitants. A child appears once, in the first
    household of one of its parents."""
    home = {}
    households = []
    for index in sorted(residents):
        if index in home:
            continue
        members = [index]
        partner = spouse.get(index)
        if partner is not None and partner not in home:
            members.append(partner)
        for member in members:
            home[member] = len(households)
        households.append(members)
    # Widowed parents move in with a married grown child here.
    for index in sorted(widowed):
        own = households[home[index]]
        if len(own) != 1:
            continue
        married_children = sorted(child for child, ps in parents.items()
                                  if index in ps and child in spouse and home.get(child) != home[index])
        if married_children and rng.random() < WIDOW_JOINS:
            target = home[married_children[0]]
            own.remove(index)
            households[target].append(index)
            home[index] = target
    households = [h for h in households if h]
    # Children living here: with a parent's household (the first one met;
    # parents share one anyway).
    for members in households:
        for member in list(members):
            members.extend(children_here.get(member, ()))
    seen = set()
    result = []
    for members in households:
        unique = [m for m in members if not (m in seen or seen.add(m))]
        if unique:
            result.append(unique)
    return result


def _ranks(values):
    """{key: rank 0..1} by value (ties by key)."""
    order = sorted(values, key=lambda key: (values[key], key))
    n = len(order)
    return {key: (i / (n - 1) if n > 1 else 0.5) for i, key in enumerate(order)}


def place_households(seed, households, districts, info, segregation):
    """The district number of each household: [number], in the order of
    `households`.

    districts: [{"number", "wealth", "adults", "neighbours", "race" (of a
    racial quarter or None)}]; info: per household {"wealth" (gp, its
    members together), "race", "adults" (inhabitants in it), "owner_of"
    (district number of a business one of them owns, or None), "works_in"
    (district number of a workplace, or None)}."""
    if not districts:
        return [None] * len(households)
    rng = make_rng(seed, "households")
    numbers = [d["number"] for d in districts]
    by_number = {d["number"]: d for d in districts}
    district_rank = _ranks({d["number"]: d["wealth"] for d in districts})
    household_rank = _ranks({i: h["wealth"] for i, h in enumerate(info)})
    room = {d["number"]: d["adults"] for d in districts}
    placed_race = {n: {} for n in numbers}
    placed_total = {n: 0 for n in numbers}
    s = segregation / 100
    people = sum(h["adults"] for h in info) or 1
    town_share = {}
    for h in info:
        town_share[h["race"]] = town_share.get(h["race"], 0) + h["adults"] / people
    staff_same = STAFF_SAME * (1 - STAFF_SEGREGATION * s)
    staff_near = STAFF_NEIGHBOUR * (1 - STAFF_SEGREGATION * s)
    result = [None] * len(households)

    def settle(i, number):
        result[i] = number
        room[number] -= info[i]["adults"]
        placed_total[number] += info[i]["adults"]
        race = info[i]["race"]
        placed_race[number][race] = placed_race[number].get(race, 0) + info[i]["adults"]

    def score(i, number, wealth_rank):
        d = by_number[number]
        fit = math.exp(-((wealth_rank - district_rank[number]) / WEALTH_WIDTH) ** 2) + WEALTH_FLOOR
        race = info[i]["race"]
        if s:
            # Like draws like: a district where the race is commoner than in
            # the town draws more of it, so enclaves grow by themselves. The
            # town's own mix stands in for the first ENCLAVE_PRIOR adults, so
            # a single early household does not make an enclave.
            local = ((placed_race[number].get(race, 0) + ENCLAVE_PRIOR * town_share[race])
                     / (placed_total[number] + ENCLAVE_PRIOR))
            fit *= (local / town_share[race]) ** (RACE_POWER * s)
        if d.get("race"):
            fit *= (1 + QUARTER_PULL * s) if d["race"] == race else max(0.02, 1 - QUARTER_PUSH * s)
        capacity = max(d["adults"], 1)
        fit *= max(0.0, room[number]) / capacity
        return fit

    order = list(range(len(households)))
    rng.shuffle(order)
    # Households of a race with a quarter come first: each lives in a quarter
    # of its race with the chance quarter_share(segregation), the share the
    # quarters were sized for, before others fill them. Then owners (they live
    # at their business), staff, the rest.
    quartered = {d["race"] for d in districts if d.get("race")}
    order.sort(key=lambda i: (info[i]["race"] not in quartered, info[i].get("owner_of") is None,
                              info[i].get("works_in") is None))
    quarters = {}
    for d in districts:
        if d.get("race"):
            quarters.setdefault(d["race"], []).append(d["number"])
    in_quarter = quarter_share(segregation)
    for i in order:
        own = quarters.get(info[i]["race"])
        if own and rng.random() < in_quarter:
            # Quarters are sized for this share of their race (engine/districts.py).
            open_ = {n: room[n] for n in own if room[n] > 0}
            if open_:
                settle(i, weighted_choice(rng, open_))
                continue
        if info[i].get("owner_of") is not None:
            settle(i, info[i]["owner_of"])
            continue
        work = info[i].get("works_in")
        if work is not None:
            roll = rng.random()
            if roll < staff_same:
                settle(i, work)
                continue
            if roll < staff_same + staff_near and by_number[work]["neighbours"]:
                near = {n: max(room[n], 0) + 1 for n in by_number[work]["neighbours"] if n in by_number}
                if near:
                    settle(i, weighted_choice(rng, near))
                    continue
        wealth_rank = min(1.0, max(0.0, household_rank[i] + rng.gauss(0, WEALTH_NOISE)))
        weights = {n: score(i, n, wealth_rank) for n in numbers}
        if not any(w > 0 for w in weights.values()):
            weights = {n: max(room[n], 0) + 1 for n in numbers}  # all full: the least crowded
        settle(i, weighted_choice(rng, weights))
    return result

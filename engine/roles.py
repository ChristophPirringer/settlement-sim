"""Settlement roles: the offices and positions of note (mayor, council,
priest, captain of the watch, ...) and who holds them. Pure Python, no Django.

A role is not a class or a profession: it is a position in the settlement,
held by one of its adult inhabitants (or vacant). The roles and their seat
ranges per community size come from the settlement roles catalogue
(rules/data/srd/roles.json, see docs/generator-design.md).

1. Seats (seat_counts): every role of the settlement's size gets a number
   of seats within its range. Roles are cumulative (effective_seats): one
   listed for a smaller size carries over to larger ones, growing, until
   its successor takes over (Headman -> Mayor -> Lord Mayor). A role whose range starts at 0 is
   there by chance (PRESENCE times its weight from the sliders and tags,
   engine/weights.py); a role tied to a workplace (requires_business) only
   exists if the settlement has one, and has no more seats than there are
   such workplaces. Larger settlements within a size and a higher weight
   give more seats.
2. Holders (assign_holders), the roles in the order given (world/
   generation.py: roles tied to a workplace first, so the miller is the
   Miller, then section by section), one seat after the other; nobody holds
   two seats of one role. Each adult inhabitant gets a score (role_score): matching
   profession, owning or working at a matching business, a likely class,
   level, and the role's qualities (elder, wealthy, devout). The holder is
   drawn by score among the best few, so the best candidate usually but not
   always wins. A person holds at most ROLE_LIMIT roles (more in small
   places, where offices are combined).
3. Vacancies: a seat is vacant with VACANCY_CHANCE (the previous holder died
   recently, if a recent death fits, else left, or the office is
   contested), or when nobody fits at all (half the time; else the best of
   the unfitting candidates takes it).
"""
import math

from .weights import Rule, effective_weight

# The catalogue's sizes, smallest first, with the size names of
# engine/demographics.py.
SIZES = {
    "Thorp": "thorp", "Hamlet": "hamlet", "Village": "village", "Small town": "small-town",
    "Large town": "large-town", "Small city": "small-city", "Large city": "large-city",
    "Metropolis": "metropolis",
}
QUALITIES = ("elder", "wealthy", "devout")

SEAT_GROWTH = 1.5                    # per size step for a role carried over
SEAT_GROWTH_CAP = 4.0                # at most this many times the last listed range
PRESENCE = 0.5                       # chance of an optional role at weight 1
VACANCY_CHANCE = 0.05
ROLE_LIMIT = {"thorp": 3, "hamlet": 3, "village": 2}   # elsewhere 1
SHORTLIST = 6                        # the holder is drawn among the best this many
CLASS_POOL = 40                      # per class, the highest-level candidates looked at
LEVEL_POWER = 2.5                    # a holder's score grows with (1 + level) ** this

# Score factors.
PROFESSION_MATCH = 25.0
PROFESSION_CATEGORY_MATCH = 6.0
OWNER_MATCH = 15.0
STAFF_MATCH = 5.0
PC_CLASS_MATCH = 4.0
NPC_CLASS_MATCH = 2.0
OTHER_CLASS = 0.2
SECOND_ROLE = 0.25
ELDER = {"adult": 0.5, "middle": 1.5, "old": 2.0, "venerable": 1.2}
NO_DEITY = 0.05

VACANCY_DIED = "died"
VACANCY_LEFT = "left"
VACANCY_CONTESTED = "contested"
VACANCY_UNFILLED = "unfilled"


def validate_role_data(seats, qualities, rules, parameters, tags):
    """Raise ValueError if a role's seats, qualities or rules are malformed."""
    if not isinstance(seats, dict) or not seats:
        raise ValueError("Seats must be {size: [fewest, most]} for at least one size.")
    for size, span in seats.items():
        if size not in SIZES.values():
            raise ValueError(f"Unknown size {size!r}; use one of: {', '.join(SIZES.values())}.")
        if (not isinstance(span, list) or len(span) != 2
                or not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in span)
                or span[0] > span[1] or span[1] < 1):
            raise ValueError(f"Seats for {size} must be [fewest, most], 0 <= fewest <= most, most >= 1.")
    for quality in qualities:
        if quality not in QUALITIES:
            raise ValueError(f"Unknown quality {quality!r}; use one of: {', '.join(QUALITIES)}.")
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("Each rule must be an object.")
        try:
            built = Rule(**rule)
        except TypeError as error:
            raise ValueError(f"Bad rule {rule!r}: {error}") from None
        if built.parameter and built.parameter not in parameters:
            raise ValueError(f"Unknown slider {built.parameter!r}.")
        for tag in (built.requires_tag, built.forbids_tag, built.boost_tag):
            if tag and tag not in tags:
                raise ValueError(f"Unknown tag {tag!r}.")


def first_size(seats):
    """The position (0 = thorp) of the smallest size a role is listed for, or None."""
    order = list(SIZES.values())
    listed = [order.index(size) for size in seats or {} if size in order]
    return min(listed) if listed else None


def effective_seats(seats, size, stop=None):
    """(fewest, most, carried) seats of a role in a size, or None.

    Roles are cumulative: a role listed for a smaller size carries over to
    the larger ones it is not listed for, growing by SEAT_GROWTH per size
    step (at most SEAT_GROWTH_CAP times), and is then always there (at
    least one seat). A single office ([1, 1]) stays one seat. It stops at stop, the position of the size where its
    successor is first listed. A size the role is listed for keeps the
    catalogue's range.
    """
    order = list(SIZES.values())
    if size in (seats or {}):
        low, high = seats[size]
        return low, high, False
    position = order.index(size)
    if stop is not None and position >= stop:
        return None
    smaller = [i for i in range(position) if order[i] in (seats or {})]
    if not smaller:
        return None
    last = max(smaller)
    low, high = seats[order[last]]
    if (low, high) == (1, 1):        # a single office stays one seat
        return 1, 1, True
    factor = min(SEAT_GROWTH_CAP, SEAT_GROWTH ** (position - last))
    high = max(1, round(high * factor))
    return min(high, max(1, round(low * factor))), high, True


def successor_stops(roles):
    """{role slug: the position where its successor is first listed} for
    role dicts with "slug", "seats" and "successor".

    The role carries over until its successor is first listed; where the
    two are listed side by side, the hand-off is after the role's own last
    listing (no carrying over at all).
    """
    order = list(SIZES.values())
    by_slug = {role["slug"]: role for role in roles}
    stops = {}
    for role in roles:
        successor = by_slug.get(role.get("successor") or "")
        start = first_size(successor.get("seats")) if successor is not None else None
        listed = [order.index(size) for size in role.get("seats") or {} if size in order]
        if start is not None and listed:
            stops[role["slug"]] = max(start, max(listed) + 1)
    return stops


def role_weight(role, parameters, tags):
    return effective_weight(1.0, [Rule(**rule) for rule in role.get("rules") or ()], parameters, tags)


def seat_counts(rng, roles, size, position, parameters, tags, business_counts):
    """{role slug: seats} for the roles of one settlement.

    roles:           role dicts in catalogue order ("slug", "seats" or
                     "span": (fewest, most) for this size, "businesses",
                     "requires_business", "rules").
    size:            the size key (SIZES values).
    position:        0..1, where the population lies within its size.
    business_counts: {business type slug: number in the settlement}.
    """
    counts = {}
    for role in roles:
        span = role.get("span") or (role.get("seats") or {}).get(size)
        if not span:
            continue
        low, high = span
        available = sum(business_counts.get(slug, 0) for slug in role.get("businesses") or ())
        if role.get("requires_business"):
            if not available:
                continue
            high = min(high, available)
            low = min(low, high)
        weight = role_weight(role, parameters, tags)
        if weight <= 0:
            continue
        if low == 0:
            if rng.random() >= min(0.95, PRESENCE * weight):
                continue
            low = 1
        # Where in the range: the settlement's place within its size and
        # chance, half each; a weight above 1 leans towards more seats.
        share = (position + rng.random()) / 2
        share = share ** (1 / weight) if weight > 0 else share
        counts[role["slug"]] = low + min(high - low, int(share * (high - low + 1)))
    return counts


def role_score(role, candidate, held):
    """How well an inhabitant fits a role (0: not at all, e.g. too many roles).

    candidate: {"class", "level", "profession", "profession_category",
                "owns": set of business type slugs, "works": slug or None,
                "age_group", "wealth", "deity": bool}
    held:      how many roles the candidate holds already, and the limit:
               (count, limit).
    """
    count, limit = held
    if count >= limit:
        return 0.0
    score = 1.0
    fits = False
    if candidate.get("profession") in (role.get("professions") or ()):
        score *= PROFESSION_MATCH
        fits = True
    elif candidate.get("profession_category") in (role.get("profession_categories") or ()):
        score *= PROFESSION_CATEGORY_MATCH
        fits = True
    businesses = set(role.get("businesses") or ())
    if candidate.get("owns", set()) & businesses:
        score *= OWNER_MATCH
        fits = True
    elif candidate.get("works") in businesses:
        score *= STAFF_MATCH
        fits = True
    if candidate["class"] in (role.get("pc_classes") or ()):
        score *= PC_CLASS_MATCH
        fits = True
    elif candidate["class"] in (role.get("npc_classes") or ()):
        score *= NPC_CLASS_MATCH
        fits = True
    elif not fits:
        # Another class counts against only those whose job does not fit
        # either: the miller is the Miller whatever his class.
        score *= OTHER_CLASS
    score *= (1 + candidate.get("level", 1)) ** LEVEL_POWER
    qualities = role.get("qualities") or ()
    if "elder" in qualities:
        score *= ELDER.get(candidate.get("age_group"), 1.0)
    if "wealthy" in qualities:
        score *= 1 + math.log10(1 + max(0, candidate.get("wealth") or 0)) / 2
    if "devout" in qualities and not candidate.get("deity"):
        score *= NO_DEITY
    if count:
        score *= SECOND_ROLE
    return score if fits else -score  # below 0: possible, but nothing fits


def assign_holders(rng, roles, counts, candidates, size, recent_deaths=(), taken=()):
    """The seats: [(role slug, seat number, holder index or None, vacancy,
    predecessor index or None)].

    candidates:    {index: candidate dict (role_score)}.
    recent_deaths: indexes of adults who died lately, for "died" vacancies.
    taken:         indexes that hold a role given elsewhere (guildmasters).
    """
    limit = ROLE_LIMIT.get(size, 1)
    held = {index: 1 for index in taken}
    deaths = list(recent_deaths)
    # Indexes to look at per role: everyone with a matching profession or
    # business, plus the highest-level members of each likely class.
    by_class, by_profession, by_category, by_business = {}, {}, {}, {}
    for index, candidate in candidates.items():
        by_class.setdefault(candidate["class"], []).append(index)
        by_profession.setdefault(candidate.get("profession"), []).append(index)
        by_category.setdefault(candidate.get("profession_category"), []).append(index)
        for slug in set(candidate.get("owns") or ()) | {candidate.get("works")}:
            by_business.setdefault(slug, []).append(index)
    for members in by_class.values():
        members.sort(key=lambda i: (-candidates[i].get("level", 1), -(candidates[i].get("wealth") or 0), i))

    seats = []
    for role in roles:
        number = counts.get(role["slug"], 0)
        if not number:
            continue
        pool = set()
        for slug in list(role.get("pc_classes") or ()) + list(role.get("npc_classes") or ()):
            pool.update(by_class.get(slug, ())[:CLASS_POOL])
        for slug in role.get("professions") or ():
            pool.update(by_profession.get(slug, ()))
        for slug in role.get("profession_categories") or ():
            pool.update(by_category.get(slug, ()))
        for slug in role.get("businesses") or ():
            pool.update(by_business.get(slug, ()))
        if not pool:
            pool = set(candidates)
        for seat in range(1, number + 1):
            pool -= {holder for slug, _n, holder, _v, _p in seats if slug == role["slug"]}
            if rng.random() < VACANCY_CHANCE:
                roll = rng.random()
                if roll < 0.5 and deaths:
                    seats.append((role["slug"], seat, None, VACANCY_DIED, deaths.pop(0)))
                elif roll < 0.75:
                    seats.append((role["slug"], seat, None, VACANCY_LEFT, None))
                else:
                    seats.append((role["slug"], seat, None, VACANCY_CONTESTED, None))
                continue
            scored = [(role_score(role, candidates[i], (held.get(i, 0), limit)), i) for i in sorted(pool)]
            fitting = sorted(((s, i) for s, i in scored if s > 0), key=lambda pair: (-pair[0], pair[1]))
            if not fitting:
                others = sorted(((-s, i) for s, i in scored if s < 0), key=lambda pair: (-pair[0], pair[1]))
                if not others or rng.random() < 0.5:
                    seats.append((role["slug"], seat, None, VACANCY_UNFILLED, None))
                    continue
                fitting = others
            shortlist = fitting[:SHORTLIST]
            chosen = rng.choices([i for _s, i in shortlist], weights=[s for s, _i in shortlist])[0]
            held[chosen] = held.get(chosen, 0) + 1
            seats.append((role["slug"], seat, chosen, "", None))
    return seats

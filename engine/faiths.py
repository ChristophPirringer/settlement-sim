"""Which faiths are established in a settlement, and their followers.

Pure Python, no Django.

PROVISIONAL rules (my assumptions): a settlement has only a handful of
organized faiths, and their number grows slowly with the number of followers.
Every sizeable race also has its racial patron among them. Everyone follows
one of the established faiths.
"""
import math

from .apportion import apportion_at_least_one
from .rng import make_rng, weighted_choice

# The most faiths any settlement has because of its size, however large.
# Racial patrons can raise the number above this.
MAX_FAITHS = 12

# A race that makes up at least this share of the population has its racial
# patron among the established faiths. Dominant races always do.
PATRON_SHARE = 0.15


def established_count(followers):
    """How many organized faiths a settlement with this many followers has.

    Roughly 1 for a hamlet, 4 for 100 followers, 7 for 1,000, 10 for 10,000.
    """
    if followers < 1:
        return 0
    return max(1, min(MAX_FAITHS, round(3 * math.log10(followers) - 2)))


def racial_patrons(race_shares, affinities, weights, always=(), minimum=PATRON_SHARE):
    """The racial patrons of a settlement, strongest first.

    A race has a patron if it makes up at least `minimum` of the population or
    is listed in `always` (the dominant races). Its patron is the deity tied to
    that race with the highest weight. Deities with a weight of 0 (ruled out
    here, e.g. an underground god in a surface town) are never patrons.

    race_shares: dict of race slug -> share of the population (0 to 1).
    affinities:  dict of deity slug -> list of race slugs it is tied to.
    weights:     dict of deity slug -> weight in this settlement.
    Races that share a patron give only one patron.
    """
    wanted = {race for race, share in race_shares.items() if share >= minimum}
    wanted |= {race for race in always if race_shares.get(race, 0) > 0}

    patrons = set()
    for race in sorted(wanted):
        candidates = {
            slug: weights.get(slug, 0)
            for slug, races in affinities.items()
            if race in races and weights.get(slug, 0) > 0
        }
        if candidates:
            patrons.add(min(candidates, key=lambda slug: (-candidates[slug], slug)))

    return sorted(patrons, key=lambda slug: (-weights[slug], slug))


def choose_established(seed, label, weights, count, required=()):
    """Pick `count` different candidates by seeded weighted draws.

    The `required` candidates come first (as many as fit into `count`, in the
    given order); the rest are drawn by weight, so heavier candidates are more
    likely. Candidates with a weight of zero (or less) are never picked. If
    fewer than `count` candidates can be picked, all of them are returned.
    """
    remaining = {key: w for key, w in weights.items() if w > 0}
    rng = make_rng(seed, label, "established")

    chosen = []
    for key in required:
        if key in remaining and len(chosen) < count:
            chosen.append(key)
            del remaining[key]

    while remaining and len(chosen) < count:
        pick = weighted_choice(rng, remaining)
        chosen.append(pick)
        del remaining[pick]  # no candidate can be drawn twice
    return chosen


def distribute_faiths(seed, label, followers, weights, patrons=()):
    """Split `followers` people between the settlement's established faiths.

    patrons: deities that are always established (see racial_patrons). They
             raise the number of faiths if there are more of them than the
             formula allows, but never above the number of followers; if there
             are too many, the strongest are kept.

    Returns a dict with every key of `weights`: the established faiths get at
    least one follower each, all others get 0, and the counts add up to
    `followers`.
    """
    result = {key: 0 for key in weights}
    if followers < 1:
        return result

    # Only patrons that can exist here, strongest first.
    patrons = sorted(
        {slug for slug in patrons if weights.get(slug, 0) > 0},
        key=lambda slug: (-weights[slug], slug),
    )
    count = min(max(established_count(followers), len(patrons)), followers)

    established = choose_established(seed, label, weights, count, required=patrons)
    if not established:
        raise ValueError("No candidate has a weight above zero.")

    result.update(apportion_at_least_one(followers, {key: weights[key] for key in established}))
    return result
"""Relationships between inhabitants: close friends, amicable, adverse and
hostile. Pure Python, no Django; seeded randomness only.

Decided with the user (2026-12-12):

- A relationship is how one person sees another: one-sided. Each pair has
  one affinity, the same from both sides (pair_affinity): chance (the
  pair's own stream), how well their personalities get on
  (engine/personality.compatibility) and their alignments. Each person adds
  a small bias of their own (bias: more trusting or more suspicious, at most
  BIAS either way), and the result falls in a band (band): hostile, adverse,
  nothing, amicable, close friend. As the bias is small and the bands wide,
  two people's views of each other differ by at most one step, and never
  run from friendly to hostile.
- Only living adult inhabitants take part. Immediate family never appears:
  partner, parents and grandparents (all ancestors), children and
  grandchildren (all descendants), siblings, aunts and uncles, nieces and
  nephews (family_circles).
- The candidates come from four sources: work (the same workplace, its
  owner, the staff of a business one owns), extended family (cousins and
  further, in-laws and further), the same class (any class on the path, at
  most one level apart in it) and any fellow inhabitant. Someone in more
  than one counts for the first.
- A person has 4 to 12 relationships (4 + Binomial(8, 0.4): 7 on average),
  fewer only when too few candidates fall in a band. Per source at most one
  close friend and one hostile, at most two amicable and two adverse
  (CAPS). The extremes are rarer: each pick takes a category by
  CATEGORY_WEIGHT among those with a candidate left, then a source by
  SOURCE_WEIGHT, then a candidate of that band at random.

Everything here follows from stored facts (alignment, personality, family
links, workplace, classes): a person's relationships do not depend on who
else has been detailed before them.
"""
import hashlib
from functools import lru_cache
from statistics import NormalDist

from .personality import compatibility
from .rng import make_rng

_NORMAL = NormalDist()

CATEGORIES = ("close", "amicable", "adverse", "hostile")
SOURCES = ("work", "family", "class", "citizen")
CAPS = {"close": 1, "amicable": 2, "adverse": 2, "hostile": 1}
CATEGORY_WEIGHT = {"close": 1, "amicable": 3, "adverse": 3, "hostile": 1}
SOURCE_WEIGHT = {"work": 2, "family": 2, "class": 1.5, "citizen": 1}
FEWEST, EXTRA, EXTRA_CHANCE = 4, 8, 0.4    # 4 + Binomial(8, 0.4): 4 to 12
SAMPLE = 40            # candidates looked at per source (large pools are sampled)
BIAS = 0.3             # a person's own lean, at most this either way
CLOSE, FRIENDLY = 2.0, 1.0       # affinity bands: >= CLOSE close friend, >= FRIENDLY amicable,
ADVERSE, HOSTILE = -1.0, -2.0    # <= ADVERSE adverse, <= HOSTILE hostile, else nothing
COMPATIBILITY_MEAN = 0.25        # personalities: centred, so chance stays the main part
FAMILY_DEPTH = 4                 # generations followed up and down


@lru_cache(maxsize=256)
def alignment_affinity(a, b):
    """How two alignments get on: good and evil clash, law and chaos a
    little; a shared side helps a little. A project decision."""
    if not a or not b:
        return 0.0
    law_a, law_b = (a[0] if a != "N" else "N"), (b[0] if b != "N" else "N")
    moral_a, moral_b = a[-1], b[-1]
    score = 0.0
    if {moral_a, moral_b} == {"G", "E"}:
        score -= 0.7
    elif moral_a == moral_b == "G":
        score += 0.3
    if {law_a, law_b} == {"L", "C"}:
        score -= 0.3
    elif law_a == law_b and law_a in "LC":
        score += 0.15
    return score


def pair_chance(seed, a, b):
    """The pair's own luck: a standard normal draw, the same from both sides.
    A hash instead of a random stream per pair (far faster, as stable)."""
    low, high = sorted((a, b))
    digest = hashlib.blake2b(f"{seed}:affinity:{low}:{high}".encode(), digest_size=8).digest()
    share = (int.from_bytes(digest, "big") + 0.5) / 2 ** 64
    return _NORMAL.inv_cdf(share)


def pair_affinity(seed, a, b, people):
    """The affinity of a pair: the same from both sides."""
    chance = pair_chance(seed, a, b)
    first, second = people[a], people[b]
    return (chance + compatibility(first["personality"], second["personality"]) - COMPATIBILITY_MEAN
            + alignment_affinity(first["alignment"], second["alignment"]))


def bias(seed, index):
    return make_rng(seed, "relationship bias", index).uniform(-BIAS, BIAS)


def band(value):
    """The category an affinity falls in, or None."""
    if value >= CLOSE:
        return "close"
    if value >= FRIENDLY:
        return "amicable"
    if value <= HOSTILE:
        return "hostile"
    if value <= ADVERSE:
        return "adverse"
    return None


def view(seed, a, b, people):
    """How a sees b, without the limits: a category or None."""
    return band(pair_affinity(seed, a, b, people) + bias(seed, a))


class Society:
    """The facts relationships are drawn from, for one settlement.

    people: {index: {"adult": bool (a living adult inhabitant),
    "alignment", "personality" (code or None), "workplace" (a business key
    or None), "owns": [business keys], "classes": {slug: levels},
    "mother", "father", "partner" (indexes or None)}}."""

    def __init__(self, seed, people):
        self.seed = seed
        self.people = people
        self.children = {}
        for index, person in people.items():
            for parent in (person["mother"], person["father"]):
                if parent is not None:
                    self.children.setdefault(parent, set()).add(index)
        self.partners = {}
        for index, person in people.items():
            if person["partner"] is not None:
                self.partners.setdefault(index, set()).add(person["partner"])
                self.partners.setdefault(person["partner"], set()).add(index)
        self.adults = sorted(i for i, p in people.items() if p["adult"])
        self.adult_set = set(self.adults)
        self.staff, self.owners = {}, {}
        for index in self.adults:
            person = people[index]
            if person["workplace"] is not None:
                self.staff.setdefault(person["workplace"], set()).add(index)
            for key in person["owns"]:
                self.owners.setdefault(key, set()).add(index)
        self.by_class = {}
        for index in self.adults:
            for slug, levels in people[index]["classes"].items():
                self.by_class.setdefault(slug, {}).setdefault(levels, set()).add(index)

    # Families ----------------------------------------------------------------

    def _parents(self, index):
        person = self.people.get(index)
        if not person:
            return set()
        return {p for p in (person["mother"], person["father"]) if p is not None}

    def _up(self, index, depth):
        """Ancestors up to depth generations: {index: generations up}."""
        found, layer = {}, {index}
        for generation in range(1, depth + 1):
            layer = {p for i in layer for p in self._parents(i)} - set(found) - {index}
            for parent in layer:
                found[parent] = generation
        return found

    def _down(self, index, depth):
        found, layer = set(), {index}
        for _generation in range(depth):
            layer = {c for i in layer for c in self.children.get(i, ())} - found - {index}
            found |= layer
        return found

    def _siblings(self, index):
        return {c for p in self._parents(index) for c in self.children.get(p, ())} - {index}

    def family_circles(self, index):
        """(immediate family, extended family) of a person: sets of indexes."""
        ancestors = self._up(index, FAMILY_DEPTH)
        siblings = self._siblings(index)
        immediate = set(ancestors) | self._down(index, FAMILY_DEPTH) | siblings
        immediate |= self.partners.get(index, set())
        immediate |= {s for parent in self._parents(index) for s in self._siblings(parent)}  # aunts, uncles
        immediate |= {c for s in siblings for c in self.children.get(s, ())}                # nieces, nephews
        immediate.discard(index)

        def blood(person):
            # Everyone descended from the person's ancestors up to
            # great-grandparents (cousins and their children, great-aunts...).
            roots = {a for a, generation in self._up(person, 3).items()}
            kin = set(roots)
            for root in roots:
                kin |= self._down(root, FAMILY_DEPTH)
            return kin | self._down(person, FAMILY_DEPTH)

        own = blood(index)
        partners = self.partners.get(index, set())
        in_laws = set()
        for partner in partners:
            in_laws |= blood(partner) | {partner}
        for relative in own | in_laws:
            in_laws |= self.partners.get(relative, set())
        extended = (own | in_laws) - immediate - {index}
        return immediate, extended

    # Candidates --------------------------------------------------------------

    def pools(self, index):
        """{source: sorted candidates}, immediate family and non-adults left out."""
        person = self.people[index]
        immediate, extended = self.family_circles(index)
        work = set()
        if person["workplace"] is not None:
            work |= self.staff.get(person["workplace"], set()) | self.owners.get(person["workplace"], set())
        for key in person["owns"]:
            work |= self.staff.get(key, set()) | self.owners.get(key, set())
        same_class = set()
        for slug, levels in person["classes"].items():
            buckets = self.by_class.get(slug, {})
            for near in (levels - 1, levels, levels + 1):
                same_class |= buckets.get(near, set())
        adults = self.adult_set
        excluded = immediate | {index}
        return {
            "work": sorted((work & adults) - excluded),
            "family": sorted((extended & adults) - excluded),
            "class": sorted((same_class & adults) - excluded),
        }, excluded

    def relationships(self, index):
        """[(other index, category, source)] for one person, sorted; empty for
        anyone who is not a living adult inhabitant."""
        if index not in self.people or not self.people[index]["adult"]:
            return []
        rng = make_rng(self.seed, "relationships", index)
        wanted = FEWEST + sum(rng.random() < EXTRA_CHANCE for _ in range(EXTRA))
        own_bias = bias(self.seed, index)
        available = {source: {category: [] for category in CATEGORIES} for source in SOURCES}
        seen = set()
        pools, excluded = self.pools(index)
        for source in SOURCES:
            if source == "citizen":
                # Everyone else: a sample drawn straight from the inhabitants,
                # large enough to leave SAMPLE once the others are taken out.
                skip = excluded | seen
                draw = rng.sample(self.adults, min(len(self.adults), SAMPLE + len(skip & self.adult_set)))
                pool = sorted([i for i in draw if i not in skip][:SAMPLE])
            else:
                pool = [i for i in pools[source] if i not in seen]
                if len(pool) > SAMPLE:
                    pool = sorted(rng.sample(pool, SAMPLE))
            for other in pool:
                seen.add(other)
                category = band(pair_affinity(self.seed, index, other, self.people) + own_bias)
                if category:
                    available[source][category].append(other)

        chosen, counts = [], {source: dict.fromkeys(CATEGORIES, 0) for source in SOURCES}
        while len(chosen) < wanted:
            open_slots = [(source, category) for source in SOURCES for category in CATEGORIES
                          if available[source][category] and counts[source][category] < CAPS[category]]
            if not open_slots:
                break
            categories = [c for c in CATEGORIES if any(c == slot[1] for slot in open_slots)]
            category = _weighted(rng, categories, CATEGORY_WEIGHT)
            sources = [s for s, c in open_slots if c == category]
            source = _weighted(rng, sources, SOURCE_WEIGHT)
            other = rng.choice(available[source][category])
            available[source][category].remove(other)
            counts[source][category] += 1
            chosen.append((other, category, source))
        return sorted(chosen)

    def source_of(self, index, other):
        """Which source another person belongs to for this person, or None
        (immediate family, a child, someone not here): for hand edits."""
        pools, excluded = self.pools(index)
        for source in SOURCES[:-1]:
            if other in pools[source]:
                return source
        return "citizen" if other in self.adult_set and other not in excluded else None


def _weighted(rng, options, weights):
    total = sum(weights[option] for option in options)
    pick = rng.random() * total
    for option in options:
        pick -= weights[option]
        if pick < 0:
            return option
    return options[-1]

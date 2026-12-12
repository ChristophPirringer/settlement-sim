"""Who works where: staffing a settlement's businesses. Pure Python, no Django.

Each profession has a category; the category says which classes can do the
job and how likely each one is (CATEGORY_CLASSES). A class missing from the
table can never do it: a druid is never a blacksmith. A profession can
replace its category's weights with its own ("classes" in professions.json).

PROVISIONAL numbers (my assumptions): the class weights, the owner level
preference and the share of farmers by community size. Change them here.
"""
import math

from .rng import make_rng, weighted_choice

# Category -> class slug -> weight. Skilled work is mostly experts, simple
# work commoners, minor magic adepts; PC classes only where they fit.
CATEGORY_CLASSES = {
    "labour": {"commoner": 10, "warrior": 1, "expert": 0.2},
    "farming": {"commoner": 10, "expert": 0.5, "druid": 0.1},
    "service": {"commoner": 10, "expert": 1, "aristocrat": 0.2},
    "craft": {"expert": 10, "commoner": 3},
    "trade": {"expert": 10, "commoner": 2, "aristocrat": 1, "rogue": 0.3, "bard": 0.2},
    "learned": {"expert": 10, "aristocrat": 1, "wizard": 0.3, "cleric": 0.3, "bard": 0.2},
    "civic": {"expert": 6, "warrior": 4, "aristocrat": 2, "commoner": 1, "fighter": 0.5,
              "cleric": 0.3, "paladin": 0.2},
    "martial": {"warrior": 10, "fighter": 3, "expert": 2, "commoner": 1, "barbarian": 0.5,
                "ranger": 0.5, "paladin": 0.3},
    "wilderness": {"commoner": 6, "expert": 5, "ranger": 1.5, "warrior": 0.5, "druid": 0.5,
                   "barbarian": 0.3},
    "animal": {"expert": 6, "commoner": 4, "adept": 0.5, "druid": 0.5, "ranger": 0.5},
    "healing": {"expert": 8, "adept": 3, "cleric": 1, "commoner": 1, "druid": 0.3},
    "religious": {"adept": 5, "cleric": 5, "expert": 2, "commoner": 1, "monk": 0.5, "paladin": 0.2},
    "magical": {"adept": 10, "wizard": 4, "sorcerer": 4, "expert": 1, "bard": 0.5, "cleric": 0.3},
    "performance": {"expert": 6, "bard": 4, "commoner": 2, "rogue": 0.3},
    "criminal": {"rogue": 6, "expert": 4, "commoner": 3, "warrior": 1, "bard": 0.3,
                 "fighter": 0.3, "monk": 0.1},
}
CATEGORIES = tuple(CATEGORY_CLASSES)

# The order in which places are filled, most skilled first, so that the few
# experts, adepts and specialists are still free for the jobs that need them.
FILL_ORDER = (
    "magical", "healing", "learned", "religious", "craft", "trade", "civic", "martial",
    "performance", "criminal", "animal", "wilderness", "service", "farming", "labour",
)
assert set(FILL_ORDER) == set(CATEGORIES)

# The owner's profession is drawn this many times as often as each of the
# business's other professions for the other places.
OWNER_PROFESSION_WEIGHT = 2

# Owners: CANDIDATES people of a fitting class are considered, and one is
# picked with weight level ** OWNER_LEVEL_POWER, so owners tend to be the more
# experienced people (the levels themselves stay as the DMG counts give them).
CANDIDATES = 200
OWNER_LEVEL_POWER = 3

# The share of commoners without a business job who farm, by community size;
# the others are labourers. The farming professions and their weights follow.
FARMING_SHARE = {
    "Thorp": 0.95, "Hamlet": 0.9, "Village": 0.85, "Small town": 0.6,
    "Large town": 0.4, "Small city": 0.25, "Large city": 0.15, "Metropolis": 0.1,
}
FARM_WORK = {
    "farmer": 10, "farmhand": 6, "ploughman": 2, "reaper": 2, "shepherd": 2,
    "cowherd": 1, "swineherd": 1, "goatherd": 1, "poultry-keeper": 1, "orchardist": 1,
}
LABOUR = "labourer"
# Only these classes take country work when they have no business job.
COUNTRY_CLASSES = {"commoner"}

# Warriors without a business job serve under arms anyway. Militia service
# grows with the militarization slider (50 neutral, 0 to 100); hired swords
# and retainers do not depend on it.
MILITARY_CLASSES = {"warrior"}
MILITIA = "militiaman"
MILITARY_WORK = {MILITIA: 4, "hired-sword": 3, "retainer": 2}


def class_weights(category, override=None):
    """The class weights of a profession: its own override, or its category's."""
    if override:
        return dict(override)
    try:
        return CATEGORY_CLASSES[category]
    except KeyError:
        raise ValueError(f"Unknown profession category: {category!r}")


def validate_class_weights(weights):
    """Raise ValueError unless weights is a dict of class slug -> number above 0."""
    if not isinstance(weights, dict):
        raise ValueError("Class weights must be a dictionary of class slug -> weight.")
    for slug, weight in weights.items():
        if not isinstance(slug, str) or not slug:
            raise ValueError("Class weights need class slugs as keys.")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight <= 0:
            raise ValueError(f"{slug}: the weight must be a number above 0.")


def staff_size(seed, key, low, high):
    """How many people work at one business (owner included), low to high."""
    if not 1 <= low <= high:
        raise ValueError("A staff range needs 1 <= low <= high.")
    return make_rng(seed, "staff", key).randint(low, high)


class _Pool:
    """The people still without a job, by class and deity, with O(1) random removal."""

    def __init__(self, people):
        self.lists = {}   # (class slug, deity or "") -> [person index]
        self.totals = {}  # class slug -> how many are free
        self.level = {}
        for index, class_slug, level, deity in sorted(people, key=lambda p: (p[0], p[1], p[2], p[3] or "")):
            self.lists.setdefault((class_slug, deity or ""), []).append(index)
            self.totals[class_slug] = self.totals.get(class_slug, 0) + 1
            self.level[index] = level

    def count(self, class_slug, deity=None):
        if deity is None:
            return self.totals.get(class_slug, 0)
        return len(self.lists.get((class_slug, deity), ()))

    def take(self, rng, class_slug, owner, deity=None):
        if deity is None:
            # Any deity (or none): pick the list by its size, so every free
            # person of the class is equally likely.
            keys = [key for key in sorted(self.lists) if key[0] == class_slug and self.lists[key]]
            key = rng.choices(keys, [len(self.lists[k]) for k in keys])[0]
        else:
            key = (class_slug, deity)
        members = self.lists[key]
        if owner:
            # A few candidates; the more experienced are more likely.
            picks = {
                position: self.level[members[position]] ** OWNER_LEVEL_POWER
                for position in {rng.randrange(len(members)) for _ in range(CANDIDATES)}
            }
            position = weighted_choice(rng, picks)
        else:
            position = rng.randrange(len(members))
        members[position], members[-1] = members[-1], members[position]
        self.totals[class_slug] -= 1
        return members.pop()


GUARD_FORTUNE = 0.25   # each fortune step: a quarter more (or fewer) guards
GUARD_WEALTH = 0.3     # wealth 100: 30 % more guards, 0: 30 % fewer


def guard_count(rng, count, fortune, wealth):
    """How many guards a business keeps: a number within the type's
    [fewest, most], more for one doing well and in a wealthy settlement
    (richer goods to steal and the money to pay for watching them)."""
    low, high = count
    factor = 1 + GUARD_FORTUNE * fortune + GUARD_WEALTH * (wealth - 50) / 50
    return max(0, round(rng.randint(low, high) * factor))


def validate_guards(guards):
    """Raise ValueError unless guards is empty or {"count": [fewest, most],
    "profession": slug}."""
    if not guards:
        return
    if not isinstance(guards, dict):
        raise ValueError("Guards must be an object: {\"count\": [fewest, most], \"profession\": slug}.")
    count = guards.get("count")
    if not (isinstance(count, list) and len(count) == 2 and all(isinstance(n, int) for n in count)
            and 0 <= count[0] <= count[1]):
        raise ValueError("Guards need a count [fewest, most] with 0 <= fewest <= most.")
    if not isinstance(guards.get("profession", "guard"), str) or not guards.get("profession", "guard"):
        raise ValueError("The guards' profession must be a profession slug.")


def staff_businesses(seed, businesses, people, professions, guards=None):
    """Fill the places of every business with people of a fitting class.

    businesses:  list of (key, owner profession slug, [profession slugs], staff
                 size) or the same with a deity slug at the end: then only
                 followers of that deity work there (holy sites).
                 key identifies the business, e.g. ("mills", 2).
    people:      list of (index, class slug, level) or (index, class slug,
                 level, deity slug or None).
    professions: dict of profession slug -> (category, class weights).
    guards:      dict of business key -> (profession slug, count): that many
                 more places, for guards.
    Returns (jobs, owners): jobs is a dict of person index -> (business key,
    profession slug); owners a dict of business key -> person index.

    First every place gets its profession. Then the places are filled owners
    first, and within that the most skilled categories first (FILL_ORDER). A
    class's chance is its weight times the square root of how many of its
    people are still free, so a small class like experts gets a real share
    of the jobs that suit it. A place nobody can fill stays empty.
    """
    pool = _Pool([(*person, None) if len(person) == 3 else tuple(person) for person in people])
    jobs, owners = {}, {}

    places = []  # (is staff, fill rank, business key, place number, profession, deity)
    for key, owner_profession, all_professions, size, *rest in sorted(
            businesses, key=lambda entry: entry[0]):
        deity = rest[0] if rest else None
        places.append((False, FILL_ORDER.index(professions[owner_profession][0]), key, 0,
                       owner_profession, deity))
        rng = make_rng(seed, "staff-places", *key)
        weights = {
            slug: OWNER_PROFESSION_WEIGHT if slug == owner_profession else 1
            for slug in all_professions
        }
        for number in range(1, size):
            profession = weighted_choice(rng, weights)
            places.append((True, FILL_ORDER.index(professions[profession][0]), key, number,
                           profession, deity))
        guard_profession, count = (guards or {}).get(key, (None, 0))
        for number in range(size, size + count):
            places.append((True, FILL_ORDER.index(professions[guard_profession][0]), key, number,
                           guard_profession, deity))
    places.sort(key=lambda place: place[:5])

    for is_staff, _, key, number, profession, deity in places:
        rng = make_rng(seed, "place", *key, number)
        weights = {
            class_slug: weight * math.sqrt(pool.count(class_slug, deity))
            for class_slug, weight in professions[profession][1].items()
            if pool.count(class_slug, deity)
        }
        if not weights:
            continue
        person = pool.take(rng, weighted_choice(rng, weights), owner=not is_staff, deity=deity)
        jobs[person] = (key, profession)
        if not is_staff:
            owners[key] = person
    return jobs, owners


def country_work(seed, index, size_name):
    """The profession of a commoner without a business job: farm work or labour."""
    rng = make_rng(seed, "country-work", index)
    try:
        share = FARMING_SHARE[size_name]
    except KeyError:
        raise ValueError(f"Unknown community size: {size_name!r}")
    if rng.random() < share:
        return weighted_choice(rng, FARM_WORK)
    return LABOUR


def military_work(seed, index, militarization=50):
    """The profession of a warrior without a business job.

    Militia weight is 4 at the neutral 50 and grows linearly: 0 at slider 0,
    8 at slider 100.
    """
    if not 0 <= militarization <= 100:
        raise ValueError("Militarization must be between 0 and 100.")
    weights = dict(MILITARY_WORK)
    weights[MILITIA] = MILITARY_WORK[MILITIA] * militarization / 50
    if weights[MILITIA] <= 0:
        del weights[MILITIA]
    return weighted_choice(make_rng(seed, "military-work", index), weights)

"""Organized groups of a settlement: mercenary companies, the city watch,
criminal organizations (only when the owner asks for them) and adventuring
parties. Pure Python, no Django; see docs/generator-design.md,
"Organizations".

Everyone in a group already lives in the settlement. A company, a watch or a
criminal organization is built on the businesses of its trade (their staff
are its core) and takes on free people who suit it; an adventuring party is
made of free people of the adventuring classes, of about the same level and
alignments that can get along. Ranks follow the size of a group, much as a
town's offices follow its size, and go to the members whose class and level
suit them best.
"""
from .rng import make_rng, weighted_choice

KINDS = ("mercenaries", "watch", "criminals", "adventurers")
SIZES = ("Small city", "Large city", "Metropolis")  # from a small city up
CRIME_TYPES = ("thieves-guilds", "assassins-guilds", "smugglers")
WATCH_TYPES = ("watch-houses", "gatehouses-and-watchtowers")
MERCENARY_TYPES = ("mercenary-companies",)

MARTIAL = ("fighter", "warrior", "barbarian", "ranger", "paladin")
HEALERS = ("cleric", "adept", "druid", "paladin")
ADVENTURING = ("fighter", "barbarian", "paladin", "ranger", "rogue", "cleric", "druid", "wizard", "sorcerer", "bard", "monk")
SHADY = ("rogue", "fighter", "warrior", "barbarian", "bard", "sorcerer", "expert")

# Ranks, highest first: (key, how many for a group of n members and h bases,
# the classes that suit it). The rest are plain members (MEMBER).
# Ranks: (key, how many for a group of n members and h bases, the classes
# that suit it). The first is the leader; then the specialists, whose
# classes are few, so that a broad rank does not take their people; then the
# broad ranks. The rest are plain members (MEMBER).
RANKS = {
    "mercenaries": (
        ("captain", lambda n, h: 1, ("fighter", "paladin", "warrior", "ranger", "barbarian")),
        ("chaplain", lambda n, h: 1 if n >= 60 else 0, ("cleric",)),
        ("scout-captain", lambda n, h: 1 if n >= 60 else 0, ("ranger", "rogue")),
        ("paymaster", lambda n, h: 1 if n >= 60 else 0, ("expert", "rogue", "aristocrat")),
        ("healer", lambda n, h: 1 if n >= 15 else 0, HEALERS),
        ("quartermaster", lambda n, h: 1 if n >= 15 else 0, ("expert", "rogue", "fighter", "warrior")),
        ("lieutenant", lambda n, h: 2 if n >= 60 else 0, ("fighter", "paladin", "ranger", "warrior")),
        ("second", lambda n, h: 1 if n < 15 else 0, MARTIAL),
        ("sergeant", lambda n, h: n // 10 if n >= 15 else 0, ("fighter", "warrior", "barbarian")),
    ),
    "watch": (
        ("commander", lambda n, h: 1, ("fighter", "warrior", "paladin", "aristocrat")),
        ("investigator", lambda n, h: n // 30, ("rogue", "expert", "bard")),
        ("captain", lambda n, h: h if h >= 2 else 0, ("fighter", "warrior", "paladin")),
        ("sergeant", lambda n, h: max(1, n // 8) if n >= 6 else 0, ("warrior", "fighter")),
    ),
    "criminals": (
        ("boss", lambda n, h: 1, ("rogue", "fighter", "bard", "sorcerer", "aristocrat")),
        ("spymaster", lambda n, h: 1 if n >= 60 else 0, ("rogue", "bard")),
        ("treasurer", lambda n, h: 1 if n >= 60 else 0, ("expert", "rogue")),
        ("fence", lambda n, h: 1 if n >= 8 else 0, ("rogue", "expert")),
        ("lieutenant", lambda n, h: n // 15 if n >= 15 else 0, ("rogue", "fighter")),
        ("second", lambda n, h: 1 if n < 15 else 0, ("rogue", "fighter", "warrior")),
        ("enforcer", lambda n, h: n // 5, ("fighter", "warrior", "barbarian")),
    ),
    "adventurers": (
        ("leader", lambda n, h: 1, ADVENTURING),
    ),
}
MEMBER = {"mercenaries": "mercenary", "watch": "watchman", "criminals": "member", "adventurers": None}
# A party's members are named for what they do.
PARTY_ROLES = {"fighter": "front", "barbarian": "front", "paladin": "front", "monk": "front", "warrior": "front",
               "cleric": "healer", "druid": "healer", "wizard": "arcanist", "sorcerer": "arcanist",
               "rogue": "scout", "ranger": "scout", "bard": "scout"}

# How many a company or a criminal organization takes on besides the staff
# of its business, by community size.
RECRUITS = {"mercenaries": {"Small city": (5, 15), "Large city": (10, 30), "Metropolis": (15, 45)},
            "criminals": {"Small city": (3, 10), "Large city": (5, 20), "Metropolis": (10, 40)}}
PARTY_SIZE = (3, 6)
PARTIES = {"Small city": 2, "Large city": 4, "Metropolis": 8}  # at most, if there are enough people
LEVEL_GAP = 2  # a party's members are within this many levels of its first member

NAMES = {
    "mercenaries": {
        "patterns": {"The {adj} {noun}": 4, "The {noun} of {town}": 1, "{leader}'s {noun}": 2, "The {adj} Company": 2},
        "adj": ("Iron", "Black", "Red", "Grey", "Golden", "Silver", "Free", "Broken", "Steel", "White", "Crimson", "Lone",
                "Old", "Bloody", "Wandering"),
        "noun": ("Company", "Blades", "Lances", "Shields", "Wolves", "Hawks", "Ravens", "Banners", "Spears", "Swords", "Boars",
                 "Hounds", "Bears", "Lions"),
    },
    "watch": {
        "patterns": {"The {town} Watch": 3, "The Watch of {town}": 2, "The {town} City Guard": 2, "The {adj} Watch": 1},
        "adj": ("Night", "Lantern", "Grey", "Gate"),
        "noun": ("Watch",),
    },
    "criminals": {
        "patterns": {"The {adj} {noun}": 5, "{leader}'s {noun}": 2, "The {noun} of {town}": 1},
        "adj": ("Black", "Silent", "Grey", "Velvet", "Crooked", "Hidden", "Laughing", "Red", "Pale", "Nameless", "Sly",
                "Midnight", "Rusty"),
        "noun": ("Hand", "Knives", "Rats", "Cloaks", "Glove", "Masks", "Crows", "Lanterns", "Fingers", "Brotherhood",
                 "Kin", "Shadows", "Thorns", "Keys"),
    },
    "adventurers": {
        "patterns": {"The {adj} {noun}": 5, "{leader}'s {noun}": 2},
        "adj": ("Bold", "Wandering", "Lucky", "Golden", "Bright", "Last", "Seventh", "Restless", "Silver", "Brave", "Lost",
                "Scarlet"),
        "noun": ("Lanterns", "Seekers", "Wanderers", "Blades", "Stars", "Company", "Fellowship", "Pathfinders", "Oaths",
                 "Torches", "Shields", "Compass"),
    },
}


def has_groups(size):
    return size in SIZES


def _name(rng, kind, town, leader, used):
    table = NAMES[kind]
    for _try in range(20):
        name = weighted_choice(rng, table["patterns"]).format(
            adj=rng.choice(table["adj"]), noun=rng.choice(table["noun"]), town=town, leader=leader or town)
        if name not in used:
            used.add(name)
            return name
    name = f"{name} {len(used) + 1}"
    used.add(name)
    return name


def _fit(person, classes):
    """How well a member suits a rank: a class that suits it first, then
    the level."""
    return (person["class"] in classes, person["level"])


def assign_ranks(rng, kind, members, people, bases=1):
    """{index: rank} of a group's members (indexes, in a fixed order). Each
    rank goes to the highest-level member of a class that suits it; a rank
    nobody suits is filled last, by level, from those left."""
    left = sorted(members, key=lambda i: (-people[i]["level"], i))
    ranks, open_slots = {}, []

    def best(classes):
        return max(left, key=lambda i: (*_fit(people[i], classes), rng.random(), -i))

    for number, (rank, how_many, classes) in enumerate(RANKS[kind]):
        for _k in range(how_many(len(members), bases)):
            if not left:
                break
            chosen = best(classes)
            if number and people[chosen]["class"] not in classes:
                open_slots.append((rank, classes))
                continue
            ranks[chosen] = rank
            left.remove(chosen)
    for rank, classes in open_slots:
        if left:
            chosen = best(classes)
            ranks[chosen] = rank
            left.remove(chosen)
    for index in left:
        ranks[index] = MEMBER[kind] or PARTY_ROLES.get(people[index]["class"], "front")
    return ranks


def _free(person):
    """Not tied to a job, a business or an office, and not too old to go."""
    return not person["work"] and not person["busy"] and person["age_group"] in ("adult", "middle")


def _law(alignment):
    return (alignment or "N")[0] if len(alignment or "N") == 2 else "N"


def _moral(alignment):
    return (alignment or "N")[-1]


def _get_along(a, b):
    """Alignments that can share a party: no more than one step apart on
    either axis."""
    order = {"L": 0, "N": 1, "C": 2, "G": 0, "E": 2}
    return abs(order[_law(a)] - order[_law(b)]) <= 1 and abs(order[_moral(a)] - order[_moral(b)]) <= 1


def plan(seed, size, town, people, businesses, criminals=False):
    """The groups: [{"kind", "name", "base" (a business key or None),
    "members": {index: rank}}].

    people: {index: {"class", "level", "alignment", "age_group", "work"
    (business key or None), "busy" (owns a business or holds an office),
    "name" (for names like "Brand's Blades")}} of the living adult
    inhabitants; businesses: {key: {"type", "staff": [index]}}, key =
    (type slug, number). criminals: the owner's opt-in."""
    if not has_groups(size):
        return []
    rng = make_rng(seed, "organizations")
    taken, groups, used = set(), [], set()
    pool = sorted(i for i, p in people.items() if _free(p))

    def recruit(kind, base_staff, wanted, fits):
        free = [i for i in pool if i not in taken and fits(people[i])]
        rng.shuffle(free)
        return base_staff + free[:wanted]

    def add(kind, base, members, bases=1):
        members = sorted(set(members))
        if not members:
            return
        taken.update(members)
        ranks = assign_ranks(rng, kind, members, people, bases)
        leader = next(i for i, r in ranks.items() if r == RANKS[kind][0][0])
        groups.append({"kind": kind, "base": base, "members": ranks,
                       "name": _name(rng, kind, town, people[leader].get("family") or people[leader].get("name"), used)})

    def staff_of(key):
        return [i for i in businesses[key]["staff"] if i in people and i not in taken]

    # The watch first: one for the whole town, the staff of its watch houses
    # and gatehouses.
    houses = sorted(k for k, b in businesses.items() if b["type"] in WATCH_TYPES)
    watch = [i for key in houses for i in staff_of(key)]
    if watch:
        add("watch", next((k for k in houses if businesses[k]["type"] == "watch-houses"), houses[0]), watch,
            sum(1 for k in houses if businesses[k]["type"] == "watch-houses"))
    for key in sorted(k for k, b in businesses.items() if b["type"] in MERCENARY_TYPES):
        low, high = RECRUITS["mercenaries"][size]
        add("mercenaries", key, recruit("mercenaries", staff_of(key), rng.randint(low, high),
                                        lambda p: p["class"] in MARTIAL + ("adept", "cleric")))
    if criminals:
        for key in sorted(k for k, b in businesses.items() if b["type"] in CRIME_TYPES):
            low, high = RECRUITS["criminals"][size]
            if businesses[key]["type"] != "thieves-guilds":
                low, high = low // 3, high // 3  # assassins and smugglers keep to few
            add("criminals", key, recruit("criminals", staff_of(key), rng.randint(low, high),
                                          lambda p: p["class"] in SHADY and _law(p["alignment"]) != "L"))
    # Adventuring parties of free people, about the same level.
    taverns = sorted(k for k, b in businesses.items() if b["type"] in ("inns", "taverns-restaurants"))
    able = [i for i in pool if i not in taken and people[i]["class"] in ADVENTURING and people[i]["level"] >= 2]
    rng.shuffle(able)
    for _party in range(PARTIES[size]):
        able = [i for i in able if i not in taken]
        if len(able) < PARTY_SIZE[0]:
            break
        first = able[0]
        party, have = [first], {PARTY_ROLES.get(people[first]["class"])}
        wanted = rng.randint(*PARTY_SIZE)
        for index in able[1:]:
            if len(party) >= wanted:
                break
            p = people[index]
            if abs(p["level"] - people[first]["level"]) > LEVEL_GAP:
                continue
            if not all(_get_along(p["alignment"], people[o]["alignment"]) for o in party):
                continue
            role = PARTY_ROLES.get(p["class"])
            if role in have and len(have) < 4 and rng.random() < 0.7:
                continue  # a party looks for what it lacks
            party.append(index)
            have.add(role)
        if len(party) >= PARTY_SIZE[0]:  # they meet at an inn or a tavern
            add("adventurers", rng.choice(taverns) if taverns else None, party)
        else:
            taken.add(first)  # nobody to go with
    return groups

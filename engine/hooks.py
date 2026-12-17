"""Plot hooks: finds situations that a town really has, casts its people in
them and writes them down, with rumours. Pure Python, no Django.

The steps (docs/generator-design.md, "Hooks and rumours"):
1. every kind of hook (engine/hook_wording.py KINDS) tries to cast itself
   (the _cast_* functions below): a vacant seat needs a vacant seat, a feud
   two people who are hostile to each other. A kind that cannot is left out;
2. the kinds are drawn by weight, with few of the same group, until the town
   has enough (HOOKS_BY_SIZE). Nobody is in two hooks;
3. the text is put together from separate draws: the scene, how the seeker
   asks (by their traits), what they offer (by purse and alignment), the
   truth (by the culprit's alignment), the motive (by their own traits), how
   the town sees them, what they do when confronted, a witness and what it
   takes to make them talk, and what happens if nobody acts.

Names stay tokens in the text ("[[seeker|given]]", see tokens()), so the page
can link them and follow a new name.
"""
import re

from . import hook_people as people_words
from .hook_wording import (
    CRIMES, ENEMIES, HEARD, HEARD_ANYWHERE, KINDS, RACKET_TYPES, RACKETS, RELICS, WHY_VACANT,
)
from .rng import make_rng, weighted_choice

HOOKS_BY_SIZE = {"Thorp": 2, "Hamlet": 3, "Village": 4, "Small town": 5, "Large town": 7, "Small city": 8,
                 "Large city": 10, "Metropolis": 12}
MORAL_CHANCE = {"evil": 0.55, "neutral": 0.27, "good": 0.18}  # who is behind a hook
SAMPLE = 60          # people looked at for a part
FACE_CHANCE, SECRET_CHANCE, HALF_CHANCE, ANY_CHANCE = 0.75, 0.5, 0.7, 0.12
REWARD_SHARE, REWARD_LIMITS = 0.08, (2, 2000)
POOR, RICH = 100, 1500  # wealth in gp
DCS = {"true": (15, 20), "half": (12, 17), "false": (8, 12)}  # Gather Information
WATCH = {"law"}
RELATED = {"suspicious-death", "feud", "missing-person", "accused", "contract", "cult"}
TOKEN = re.compile(r"\[\[(\w+)\|(\w+)\]\]")


class NoCast(Exception):
    """The town has nobody for a part."""


def moral_of(person):
    return {"G": "good", "E": "evil"}.get((person["alignment"] or "N")[-1], "neutral")


def law_of(person):
    alignment = person["alignment"] or "N"
    return {"L": "lawful", "C": "chaotic"}.get(alignment[0], "neutral") if len(alignment) == 2 else "neutral"


class Town:
    """What the hooks are drawn from (gathered by world/hooks.py).

    people: {index: {"index", "full", "given", "family", "male", "noun",
    "category", "class", "level", "alignment", "wealth", "marital", "partner",
    "household", "district", "work" (business key), "owns" [business keys],
    "offices" [positions in offices], "mother", "father"}} of the living adult
    inhabitants; dead: {index: {"index", "full", "given", "family", "male",
    "years", "partner"}}; businesses: {key: {"key", "type", "group", "name",
    "owner", "staff" [index], "fortune", "deity" (name), "district",
    "guild", "master" (index of the guild's master)}}; offices: [{"name",
    "category", "importance", "holder", "vacancy", "predecessor"}]; places:
    [{"key", "name"}]; needs: [{"name", "users" [business types]}];
    organizations: [{"kind", "name", "base" (business key or None),
    "members": {index: rank}, "leader": index or None}] (engine/organizations.py).
    mind(index) gives {"moral": [trait slugs of their alignment], "families":
    [trait families, their strongest first], "hidden": bool, "secrets":
    [text]}; ties(index) gives [(index, category, source)]. dread(index)
    gives their deadly secrets (engine/secrets.py) as [{"phrase": what they
    did, after "he" or "she", with tokens "[[role|full]]" for the people it
    names, "people": {role: index}}]."""

    def __init__(self, seed, name, size, tags, people, dead, businesses, offices, places, needs, mind, ties,
                 organizations=(), dread=None):
        self.seed, self.name, self.size, self.tags = seed, name, size, set(tags)
        self.dread = dread or (lambda index: [])
        self.organizations = list(organizations)
        self.people, self.dead, self.businesses, self.offices = people, dead, businesses, offices
        self.places, self.needs, self.mind, self.ties = places, needs, mind, ties
        self.children, self.homes = {}, {}
        for index, person in people.items():
            for parent in (person["mother"], person["father"]):
                if parent is not None:
                    self.children.setdefault(parent, []).append(index)
            if person["household"] is not None:
                self.homes.setdefault(person["household"], []).append(index)


class Caster:
    """Finds the people for one kind of hook. `used`: those in other hooks."""

    def __init__(self, town, rng, used):
        self.town, self.rng, self.used = town, rng, set(used)

    def free(self, pool):
        """The people of the pool who are free, in a fixed order, sampled."""
        pool = sorted({i for i in pool if i in self.town.people and i not in self.used})
        return pool if len(pool) <= SAMPLE else sorted(self.rng.sample(pool, SAMPLE))

    def person(self, pool, weight=None):
        pool = self.free(pool)
        weights = {i: weight(self.town.people[i]) if weight else 1 for i in pool}
        if not any(w > 0 for w in weights.values()):
            raise NoCast
        chosen = weighted_choice(self.rng, weights)
        self.used.add(chosen)
        return chosen

    def culprit(self, pool, morals=("evil", "neutral", "good")):
        """Someone of the pool, evil more often than evil people are."""
        pool = [i for i in pool if i in self.town.people and i not in self.used]
        open_morals = list(morals)
        while open_morals:
            moral = weighted_choice(self.rng, {m: MORAL_CHANCE[m] for m in open_morals})
            able = [i for i in pool if moral_of(self.town.people[i]) == moral]
            if able:
                return self.person(able)
            open_morals.remove(moral)
        raise NoCast

    def decent(self, pool):
        """Someone who asks for help: mostly not evil."""
        return self.person(pool, lambda p: 0.15 if moral_of(p) == "evil" else 1)

    def pick(self, options):
        options = list(options)
        if not options:
            raise NoCast
        return self.rng.choice(options)

    def business(self, fits):
        return self.pick([b for _key, b in sorted(self.town.businesses.items()) if fits(b)])

    def owned(self, fits):
        """A business whose owner is free."""
        return self.business(lambda b: fits(b) and self.is_free(b["owner"]))

    def is_free(self, index):
        return index in self.town.people and index not in self.used

    def take(self, index):
        if not self.is_free(index):
            raise NoCast
        self.used.add(index)
        return index

    def near(self, index, sources=("home", "ties", "work")):
        """Who has to do with a person."""
        town, person, found = self.town, self.town.people[index], set()
        if "home" in sources:
            found |= {person["partner"], person["mother"], person["father"], *town.children.get(index, ())}
            found |= set(town.homes.get(person["household"], ())) if person["household"] is not None else set()
        if "ties" in sources:
            found |= {other for other, _category, _source in town.ties(index)}
        if "work" in sources and person["work"]:
            found |= set(town.businesses[person["work"]]["staff"])
        return found - {None, index}

    def family(self, index):
        return self.near(index, ("home",))

    def holders(self, fits=lambda office: True):
        return [(o["holder"], o) for o in self.town.offices if self.is_free(o["holder"]) and fits(o)]

    def groups(self, kind):
        return [g for g in self.town.organizations if g["kind"] == kind and g["members"]]

    def guard(self):
        """Someone whose business crime is: an officer of the law or of the
        watch, else any office holder."""
        law = [holder for holder, _o in self.holders(lambda o: o["category"] in WATCH)]
        law += [i for g in self.groups("watch") for i, rank in g["members"].items()
                if rank in ("commander", "captain") and self.is_free(i)]
        return self.decent(law or [holder for holder, _o in self.holders()])

    def everyone(self):
        return self.free(self.town.people)

    def enemies(self, pool, categories=("hostile",)):
        """(a, b) of the pool's people and those they cannot stand."""
        for index in self.rng.sample(pool, len(pool)):
            foes = [other for other, category, _s in self.town.ties(index) if category in categories and self.is_free(other)]
            if foes and self.is_free(index):
                return self.take(index), self.take(self.rng.choice(foes))
        raise NoCast

    def suspects(self, index):
        """Those near a person, else anyone: for the part of the culprit."""
        near = [i for i in self.near(index) if self.is_free(i)]
        return near if len(near) >= 2 else near + self.everyone()


# --- Casting -------------------------------------------------------------------
# Each returns {"cast": {role: ("person"|"dead"|"business"|"place", key)},
# "words": {...}, "known": roles the scene introduces by their office}.

BODY = re.compile(r"\b(council|federation|consortium|priesthood|elders)\b", re.I)


def _office(office):
    name = office["name"].lower()
    return f"member of the {name}" if BODY.search(name) and "member" not in name and "councillor" not in name else name


def _result(cast, known=(), **words):
    return {"cast": {role: ref if isinstance(ref, tuple) else ("person", ref) for role, ref in cast.items()},
            "words": words, "known": set(known)}


def _b(business):
    return ("business", business["key"])


CALLINGS = (("wizard", ("wizard", "sorcerer")), ("mage", ("wizard", "sorcerer")), ("priest", ("cleric", "druid", "adept")),
            ("captain", ("fighter", "warrior", "paladin", "ranger")))


def _able(c, office):
    """Those who could hold an office: of a class that suits it if there are
    two, else the most experienced people of the town."""
    people = c.town.people
    free = sorted((i for i in people if c.is_free(i)), key=lambda i: (-people[i]["level"], -people[i]["wealth"], i))
    for word, classes in CALLINGS:
        if word in office:
            suited = [i for i in free if people[i]["class"] in classes]
            if len(suited) >= 2:
                return suited[:20]
    return free[:30]


def _vacant_seat(c):
    office = c.pick([o for o in c.town.offices if o["vacancy"] in ("died", "left", "contested")])
    prominent = _able(c, office["name"].lower()) + [holder for holder, o in c.holders() if o["category"] == office["category"]]
    try:
        rivals = c.enemies(c.free(prominent), ("hostile", "adverse"))
        wicked = [i for i in rivals if moral_of(c.town.people[i]) == "evil"]
        culprit = wicked[0] if wicked else rivals[0]
        rival = next(i for i in rivals if i != culprit)
    except NoCast:
        culprit, rival = c.culprit(prominent), c.person(prominent)
    seeker = c.decent([holder for holder, _o in c.holders()] or c.everyone())
    dead = c.town.dead.get(office["predecessor"])
    reason = "died-unknown" if office["vacancy"] == "died" and not dead else office["vacancy"]
    why = c.pick(WHY_VACANT[reason]).format(predecessor=dead["full"] if dead else "")
    return _result({"culprit": culprit, "rival": rival, "seeker": seeker}, office=_office(office), why=why)


def _suspicious_death(c):
    office = c.pick([o for o in c.town.offices if o["vacancy"] == "died" and o["predecessor"] in c.town.dead])
    victim = c.town.dead[office["predecessor"]]
    kin = [i for i in [victim["partner"], *c.town.children.get(victim["index"], ())] if c.is_free(i)]
    seeker = c.decent(kin or [holder for holder, _o in c.holders()])
    culprit = c.culprit([holder for holder, o in c.holders() if o["category"] == office["category"]] + c.everyone()[:25])
    return _result({"victim": ("dead", victim["index"]), "seeker": seeker, "culprit": culprit}, office=_office(office))


def _corrupt_official(c):
    holders = dict(c.holders(lambda o: o["category"] in ("government", "law", "trade") and o["importance"] <= 2))
    culprit = c.culprit(holders)
    shop = c.owned(lambda b: b["group"] not in ("civic", "military", "religious", "crime"))
    return _result({"culprit": culprit, "shop": _b(shop), "seeker": c.take(shop["owner"])}, ["culprit"],
                   office=_office(holders[culprit]))


def _threatened_official(c):
    holders = dict(c.holders(lambda o: o["importance"] <= 2))
    seeker = c.decent(holders)
    foes = [i for i, category, _s in c.town.ties(seeker) if category in ("hostile", "adverse") and c.is_free(i)]
    culprit = c.culprit(foes or c.suspects(seeker))
    return _result({"seeker": seeker, "culprit": culprit}, ["seeker"], office=_office(holders[seeker]))


def _split_council(c):
    holders = dict(c.holders(lambda o: o["importance"] <= 2 and o["category"] in ("government", "law", "trade", "religion")))
    pool = c.free(holders)
    for index in c.rng.sample(pool, len(pool)):
        foes = [i for i, category, _s in c.town.ties(index) if category in ("hostile", "adverse") and i in holders
                and c.is_free(i)]
        if foes:
            culprit, rival = c.take(index), c.take(c.rng.choice(foes))
            break
    else:
        culprit, rival = c.culprit(pool), c.person(pool)
    if holders[culprit]["name"] == holders[rival]["name"]:
        raise NoCast
    seeker = c.decent(list(c.free(holders)) or c.everyone())
    return _result({"culprit": culprit, "rival": rival, "seeker": seeker}, ["culprit", "rival"],
                   office=_office(holders[culprit]), office2=_office(holders[rival]))


def _feud(c):
    culprit, rival = c.enemies(c.everyone())
    if moral_of(c.town.people[rival]) == "evil" and moral_of(c.town.people[culprit]) != "evil":
        culprit, rival = rival, culprit
    seeker = c.decent([i for i in c.family(rival) | c.family(culprit) if c.is_free(i)] or c.suspects(rival))
    return _result({"culprit": culprit, "rival": rival, "seeker": seeker})


def _with_family(c):
    """A person with somebody at home who would miss them."""
    pool = [i for i in c.everyone() if any(c.is_free(k) for k in c.family(i))]
    victim = c.person(pool, lambda p: 3 if p["marital"] in ("single", "courting") else 1)
    return victim, c.decent(c.family(victim))


def _missing_person(c):
    victim, seeker = _with_family(c)
    return _result({"victim": victim, "seeker": seeker, "culprit": c.culprit(c.suspects(victim))})


def _blackmail(c):
    pool = [i for i in c.everyone() if moral_of(c.town.people[i]) == "evil"]
    pool += [i for i in sorted(c.town.people) if c.is_free(i) and moral_of(c.town.people[i]) == "evil"
             and c.town.people[i]["wealth"] >= POOR][:40]
    able = [i for i in dict.fromkeys(pool) if c.town.mind(i)["hidden"] and c.town.mind(i)["secrets"]]
    seeker = c.person(able, lambda p: 3 if p["wealth"] >= RICH else 1)
    return _result({"seeker": seeker, "culprit": c.culprit(c.suspects(seeker))},
                   seekersecret=c.pick(c.town.mind(seeker)["secrets"]))


def _dark_secret(c):
    """Someone with a deadly secret; the one it names, if any, is the victim;
    who suspects it asks for help, else someone near them."""
    options = []
    for index in c.everyone():
        for secret in c.town.dread(index):
            named = {role: other for role, other in secret["people"].items() if f"[[{role}|" in secret["phrase"]}
            if len(named) <= 1 and all(c.is_free(other) and other != index for other in named.values()):
                options.append((index, secret, named))
    culprit, secret, named = c.pick(options)
    c.take(culprit)
    cast, phrase = {"culprit": culprit}, secret["phrase"]
    for role, other in named.items():
        cast["victim"] = c.take(other)
        phrase = phrase.replace(f"[[{role}|full]]", "{victim}").replace(f"[[{role}|given]]", "{victim}")
    threat = secret["people"].get("threat")
    if threat is not None and c.is_free(threat) and threat != culprit:
        cast["seeker"] = c.take(threat)
    else:
        cast["seeker"] = c.decent([i for i in c.near(culprit) if c.is_free(i)] or c.everyone())
    return _result(cast, darksecret=phrase)


def _recent(c):
    return [d for _i, d in sorted(c.town.dead.items()) if d["years"] is not None and d["years"] <= 1]


def _family_death(c):
    victim = c.pick([d for d in _recent(c) if c.is_free(d["partner"])])
    seeker = c.take(victim["partner"])
    culprit = c.culprit(c.suspects(seeker))
    return _result({"victim": ("dead", victim["index"]), "seeker": seeker, "culprit": culprit})


def _inheritance(c):
    victim = c.pick([d for _i, d in sorted(c.town.dead.items()) if d["years"] is not None and d["years"] <= 5
                     and len([k for k in c.town.children.get(d["index"], ()) if c.is_free(k)]) >= 2
                     and d["partner"] not in c.town.people])
    heirs = c.town.children[victim["index"]]
    culprit = c.culprit(heirs)
    return _result({"victim": ("dead", victim["index"]), "culprit": culprit, "seeker": c.decent(heirs)})


def _lovers(c):
    pool = [i for i in c.everyone() if c.town.people[i]["marital"] == "courting"
            and c.is_free(c.town.people[i]["partner"])]
    seeker = c.decent(pool)
    victim = c.take(c.town.people[seeker]["partner"])
    against = [i for i in c.family(victim) if c.is_free(i)] or [
        i for i, category, _s in c.town.ties(seeker) if category in ("hostile", "adverse") and c.is_free(i)]
    return _result({"seeker": seeker, "victim": victim, "culprit": c.culprit(against or c.suspects(victim))})


def _benefactor(c):
    pool = [i for i in c.everyone() + c.everyone() if moral_of(c.town.people[i]) == "good"]
    culprit = c.person([i for i in dict.fromkeys(pool) if c.town.mind(i)["hidden"] and c.town.mind(i)["secrets"]])
    return _result({"culprit": culprit, "seeker": c.decent(c.everyone())},
                   secret=c.pick(c.town.mind(culprit)["secrets"]))


def _accused(c):
    suspect = c.person([i for i in c.everyone() if any(c.is_free(k) for k in c.family(i))],
                       lambda p: {"evil": 0.2, "neutral": 1, "good": 1}[moral_of(p)] * (2 if p["wealth"] < POOR else 1))
    seeker, culprit = c.decent(c.family(suspect)), c.culprit(c.suspects(suspect))
    shop = c.business(lambda b: b["group"] not in ("civic", "crime", "military"))
    return _result({"suspect": suspect, "seeker": seeker, "culprit": culprit, "shop": _b(shop)}, crime=c.pick(CRIMES))


def _scarcity(c):
    needs = [(need, b) for need in c.town.needs for _k, b in sorted(c.town.businesses.items())
             if b["type"] in need["users"] and c.is_free(b["owner"])]
    need, shop = c.pick(needs)
    seeker = c.take(shop["owner"])
    traders = [b["owner"] for b in c.town.businesses.values() if b["group"] in ("trade", "maritime") or
               b["type"] == shop["type"]]
    return _result({"seeker": seeker, "shop": _b(shop), "culprit": c.culprit(traders)}, need=need["name"].lower())


def _rival_shops(c):
    by_type = {}
    for _key, b in sorted(c.town.businesses.items()):
        if c.is_free(b["owner"]) and b["group"] not in ("civic", "military", "religious", "crime"):
            by_type.setdefault(b["type"], []).append(b)
    pairs = [(low, high) for rows in by_type.values() for low in rows for high in rows
             if low["fortune"] <= -1 and high["fortune"] >= 1 and low["owner"] != high["owner"]]
    low, high = c.pick(pairs)
    return _result({"seeker": c.take(low["owner"]), "shop": _b(low), "shop2": _b(high), "culprit": c.take(high["owner"])})


def _theft(c):
    shop = c.owned(lambda b: len([i for i in b["staff"] if i != b["owner"] and c.is_free(i)]) >= 2
                   and b["group"] not in ("civic", "crime"))
    seeker = c.take(shop["owner"])
    return _result({"seeker": seeker, "shop": _b(shop), "culprit": c.culprit(shop["staff"])})


def _debt(c):
    lenders = [b["owner"] for b in c.town.businesses.values() if b["type"] in ("moneylenders", "banks", "moneychangers",
                                                                              "trading-houses", "auction-houses")]
    culprit = c.culprit([i for i in lenders if c.is_free(i)] or
                        [i for i in c.everyone() if c.town.people[i]["wealth"] >= RICH])
    shop = c.owned(lambda b: b["fortune"] <= -1 and b["group"] not in ("civic", "crime", "religious"))
    return _result({"culprit": culprit, "shop": _b(shop), "seeker": c.take(shop["owner"])})


def _workers(c):
    shop = c.owned(lambda b: len([i for i in b["staff"] if i != b["owner"] and c.is_free(i)]) >= 2
                   and b["group"] not in ("civic", "crime", "religious", "military"))
    return _result({"culprit": c.take(shop["owner"]), "shop": _b(shop), "seeker": c.decent(shop["staff"])})


def _guild_pressure(c):
    shop = c.owned(lambda b: b["guild"] and b["master"] != b["owner"] and c.is_free(b["master"]))
    return _result({"culprit": c.take(shop["master"]), "shop": _b(shop), "seeker": c.take(shop["owner"])},
                   guild=shop["guild"])


def _crime_business(c):
    return c.owned(lambda b: b["type"] in RACKET_TYPES)


def _racket(c):
    den = _crime_business(c)
    return _result({"culprit": c.take(den["owner"]), "seeker": c.guard()}, racket=c.pick(RACKETS[den["type"]]))


def _bribed_watch(c):
    den = _crime_business(c)
    boss = c.take(den["owner"])
    holders = dict(c.holders(lambda o: o["category"] in WATCH))
    culprit = c.culprit(holders)
    return _result({"boss": boss, "culprit": culprit, "seeker": c.guard()}, ["culprit"],
                   office=_office(holders[culprit]))


def _contract(c):
    for index in c.rng.sample(c.everyone(), min(SAMPLE, len(c.everyone()))):
        if not c.is_free(index) or c.town.people[index]["wealth"] < POOR:
            continue
        foes = [i for i, category, _s in c.town.ties(index) if category == "hostile" and c.is_free(i)
                and any(c.is_free(k) for k in c.near(i))]
        if foes:
            culprit, victim = c.take(index), c.take(c.rng.choice(foes))
            return _result({"culprit": culprit, "victim": victim, "seeker": c.decent(c.near(victim))})
    raise NoCast


HOLY = ("shrines", "chapels", "temples", "great-temples", "monasteries")


def _rival_faiths(c):
    shop = c.owned(lambda b: b["type"] in HOLY and b["deity"])
    culprit = c.take(shop["owner"])
    shop2 = c.owned(lambda b: b["type"] in HOLY and b["deity"] and b["deity"] != shop["deity"])
    rival = c.take(shop2["owner"])
    return _result({"culprit": culprit, "shop": _b(shop), "shop2": _b(shop2), "rival": rival,
                    "seeker": c.decent(c.near(rival) | c.near(culprit) or c.everyone())},
                   deity=shop["deity"], deity2=shop2["deity"])


def _relic(c):
    shop = c.owned(lambda b: b["type"] in HOLY and b["deity"])
    seeker = c.take(shop["owner"])
    staff = [i for i in shop["staff"] if c.is_free(i)]
    return _result({"seeker": seeker, "shop": _b(shop), "culprit": c.culprit(staff or c.suspects(seeker))},
                   deity=shop["deity"], relic=c.pick(RELICS))


def _cult(c):
    victim, seeker = _with_family(c)
    pool = [i for i in c.everyone() if c.town.people[i]["level"] >= 2] or c.everyone()
    return _result({"victim": victim, "seeker": seeker, "culprit": c.culprit(pool)})


def _haunting(c):
    place = c.pick(c.town.places)
    return _result({"place": ("place", place["key"]), "seeker": c.decent(c.everyone()), "culprit": c.culprit(c.everyone())})


OUTDOORS = ("hunters-and-trappers", "monster-hunters", "bounty-hunters", "livestock-markets", "guides")


def _outdoors(c):
    """Someone who knows the land: hunters, wardens, herders."""
    return [i for i, p in sorted(c.town.people.items()) if c.is_free(i) and (
        p["category"] in ("wilderness", "animal") or p["class"] in ("ranger", "druid")
        or (p["work"] and c.town.businesses[p["work"]]["type"] in OUTDOORS))]


def _beast(c):
    seeker = c.decent(_outdoors(c) or [i for i in c.everyone() if c.town.people[i]["category"] == "farming"])
    return _result({"seeker": seeker, "culprit": c.culprit((_outdoors(c) + c.everyone())[:80])})


def _bandits(c):
    shop = c.owned(lambda b: b["group"] in ("trade", "luxury", "metal", "cloth", "food", "lodging"))
    seeker = c.take(shop["owner"])
    staff = [i for i in shop["staff"] if c.is_free(i)]
    return _result({"seeker": seeker, "shop": _b(shop), "culprit": c.culprit(staff + c.suspects(seeker))})


def _sickness(c):
    healers = [i for i, p in sorted(c.town.people.items()) if c.is_free(i) and (
        p["category"] == "healing" or p["class"] in ("cleric", "druid", "adept"))]
    seeker = c.decent(healers)
    shop = c.owned(lambda b: b["group"] in ("food", "lodging") or b["type"] in ("tanners", "dyers", "market-gardens"))
    district = shop["district"] or f"the houses around {shop['name']}"
    return _result({"seeker": seeker, "shop": _b(shop), "culprit": c.take(shop["owner"])}, district=district)


def _informer(c):
    enemy = next((ENEMIES[tag] for tag in ENEMIES if tag in c.town.tags), None)
    if enemy is None:
        raise NoCast
    return _result({"seeker": c.guard(), "culprit": c.culprit(c.everyone())}, enemy=enemy)


def _mine(c):
    shop = c.owned(lambda b: b["type"] in ("mines", "quarries", "saltworks")
                   and any(i != b["owner"] and c.is_free(i) for i in b["staff"]))
    return _result({"culprit": c.take(shop["owner"]), "shop": _b(shop), "seeker": c.decent(shop["staff"])})


def _cargo(c):
    pool = [i for b in c.town.businesses.values() if b["group"] == "maritime" for i in (b["owner"], *b["staff"])]
    culprit = c.culprit(pool)
    masters = [holder for holder, o in c.holders(lambda o: "harbour" in o["name"].lower() or "customs" in o["name"].lower())]
    return _result({"culprit": culprit, "seeker": c.decent(masters or pool)})


def _magic(c):
    casters = [i for i, p in sorted(c.town.people.items()) if c.is_free(i) and (
        p["class"] in ("wizard", "sorcerer") or p["category"] == "magical")]
    culprit = c.culprit(casters)
    district = c.town.people[culprit]["district"] or c.town.name
    near = [i for i, p in sorted(c.town.people.items()) if p["district"] == c.town.people[culprit]["district"]]
    return _result({"culprit": culprit, "seeker": c.decent(near)}, district=district)


def _group(c, kind):
    """A group of the kind whose leader is free."""
    return c.pick([g for g in c.groups(kind) if c.is_free(g["leader"])])


def _unpaid_company(c):
    company = _group(c, "mercenaries")
    culprit = c.take(company["leader"])
    seeker = c.decent([holder for holder, _o in c.holders(lambda o: o["category"] in ("government", "trade", "law"))]
                      or c.everyone())
    return _result({"culprit": culprit, "seeker": seeker}, company=company["name"])


def _deserters(c):
    company = _group(c, "mercenaries")
    seeker = c.take(company["leader"])
    culprit = c.culprit([i for i in company["members"] if i != seeker])
    return _result({"seeker": seeker, "culprit": culprit}, company=company["name"])


def _gang_war(c):
    gangs = [g for g in c.groups("criminals") if c.is_free(g["leader"])]
    if len(gangs) < 2:
        raise NoCast
    one, other = c.rng.sample(gangs, 2)
    culprit, rival = c.take(one["leader"]), c.take(other["leader"])
    return _result({"culprit": culprit, "rival": rival, "seeker": c.guard()}, gang=one["name"], gang2=other["name"])


def _rotten_watch(c):
    watch = c.pick(c.groups("watch"))
    heads = [i for i, rank in watch["members"].items() if rank in ("commander", "captain", "investigator")]
    seeker = c.decent(heads or c.everyone())
    culprit = c.culprit([i for i, rank in watch["members"].items() if rank in ("sergeant", "watchman") and i != seeker])
    return _result({"seeker": seeker, "culprit": culprit}, watch=watch["name"])


def _lost_party(c):
    party = _group(c, "adventurers")
    victim = c.take(party["leader"])
    others = [i for i in party["members"] if i != victim]
    family = [i for i in c.family(victim) if c.is_free(i)]
    seeker = c.decent(family or others)
    return _result({"victim": victim, "seeker": seeker, "culprit": c.culprit(others or c.suspects(victim))},
                   party=party["name"])


# {kind: (casting, weight, {condition: weight there})}
CASTING = {
    "vacant-seat": (_vacant_seat, 3, {}), "suspicious-death": (_suspicious_death, 2.5, {}),
    "corrupt-official": (_corrupt_official, 2, {"capital": 3}), "threatened-official": (_threatened_official, 1.5, {}),
    "split-council": (_split_council, 1.5, {"capital": 2.5}),
    "feud": (_feud, 2, {}), "missing-person": (_missing_person, 2, {}), "blackmail": (_blackmail, 2, {}),
    "dark-secret": (_dark_secret, 2, {}),
    "family-death": (_family_death, 1.5, {"plague": 1}), "inheritance": (_inheritance, 1.5, {}),
    "lovers": (_lovers, 1.5, {}), "benefactor": (_benefactor, 1, {}), "accused": (_accused, 2, {}),
    "scarcity": (_scarcity, 2, {"war-torn": 4, "boomtown": 3}), "rival-shops": (_rival_shops, 1.5, {}),
    "theft": (_theft, 1.5, {}), "debt": (_debt, 1.5, {"declining": 3}), "workers": (_workers, 1.5, {"boomtown": 2.5}),
    "guild-pressure": (_guild_pressure, 1.5, {}),
    "racket": (_racket, 2.5, {}), "bribed-watch": (_bribed_watch, 2, {}), "contract": (_contract, 1.5, {}),
    "rival-faiths": (_rival_faiths, 1.2, {"holy-city": 4, "pilgrimage-site": 3}),
    "relic": (_relic, 1.5, {"holy-city": 3, "pilgrimage-site": 4}), "cult": (_cult, 1.5, {"haunted": 3}),
    "haunting": (_haunting, 1.2, {"haunted": 8}), "beast": (_beast, 1, {"monster-threatened": 8, "frontier": 2.5}),
    "bandits": (_bandits, 1, {"bandit-country": 8, "trade-route": 3}),
    "sickness": (_sickness, 1, {"plague": 6, "polluted": 5}), "informer": (_informer, 3, {"war-torn": 6, "occupied": 6}),
    "mine": (_mine, 1.5, {"mining-town": 6}), "cargo": (_cargo, 1.5, {"port": 4}),
    "magic": (_magic, 1, {"magical-nexus": 6}),
    "unpaid-company": (_unpaid_company, 2, {"war-torn": 4, "declining": 3}),
    "deserters": (_deserters, 1.5, {"war-torn": 3}),
    "gang-war": (_gang_war, 3, {}), "rotten-watch": (_rotten_watch, 2, {}),
    "lost-party": (_lost_party, 2, {"monster-threatened": 3, "frontier": 2}),
}


# --- Writing ---------------------------------------------------------------------
def tokens(text, name):
    """The text with its names filled in: name(role, form), form "full" or
    "given"; "Full" or "Given" at the start of a sentence, where "the shrine
    of Pelor" needs a capital letter."""
    return TOKEN.sub(lambda match: name(match.group(1), match.group(2)), text)


def _sentences(text):
    """Capital letters where a word or name filled in begins a sentence."""
    return re.sub(r"((?:^|[.!?] )\"?(?:\[\[\w+\|)?)([a-z])", lambda m: m.group(1) + m.group(2).upper(), text)


class _Name:
    """A person, business or place in a sentence: {culprit}, {culprit.his}."""

    def __init__(self, writer, role, row, living):
        self._writer, self._role, self._row, self._living = writer, role, row, living
        self.plain = row.get("full") or row["name"]
        self.family = row.get("family") or self.plain
        he, him, his = ("he", "him", "his") if row.get("male") else ("she", "her", "her")
        self.he, self.him, self.his, self.himself = he, him, his, f"{him}self"
        self.He, self.His = he.capitalize(), his.capitalize()

    def __format__(self, _spec):
        return self._writer.mention(self._role, self._row, self._living)


class _Writer:
    def __init__(self, town, rng, found):
        self.town, self.rng, self.cast = town, rng, found["cast"]
        self.known = set(found["known"])  # introduced by the scene: no trade
        self.met, self.rumour = set(), False
        self.alone = None  # the one person the last sentence was about
        self.owners = ()  # roles that the sentence first names as "X's"
        sources = {"person": town.people, "dead": town.dead, "business": town.businesses,
                   "place": {p["key"]: p for p in town.places}}
        self.rows = {role: sources[kind][key] for role, (kind, key) in self.cast.items()}
        given = [row["given"] for row in self.rows.values() if row.get("given")]
        self.double = {name for name in given if given.count(name) > 1}
        self.names = {role: _Name(self, role, row, self.cast[role][0] == "person") for role, row in self.rows.items()}
        self.words = {"town": town.name, **found["words"]}
        self.add_words()

    def add_words(self):
        since = self.rng.choice(people_words.SINCE)
        self.words.update(since=since, since_low=since[0].lower() + since[1:],
                          lately=self.rng.choice(people_words.LATELY))
        self.words["lately_low"] = self.words["lately"][0].lower() + self.words["lately"][1:]
        for key in ("racket", "relic", "enemy"):
            if key in self.words:
                self.words[f"{key}_low"] = self.words[f"{key}_cap"] = self.words[key]
        if "crime" in self.words:
            self.words["crime"] = self.words["crime"].format(**self.names)

    def mention(self, role, row, living):
        if "full" not in row or self.rumour:  # a business or place; a rumour gives full names
            return f"[[{role}|full]]"
        if role in self.met:
            return f"[[{role}|{'full' if not row['given'] or row['given'] in self.double else 'given'}]]"
        self.met.add(role)
        noun = row.get("noun") if living and role not in self.known and role not in self.owners else ""
        return f"the {noun} [[{role}|full]]" if noun else f"[[{role}|full]]"

    def secret(self, sentence):
        """A deadly secret is put in before the names, as it holds some."""
        return sentence.replace("{darksecret}", self.words["darksecret"]) if "darksecret" in self.words else sentence

    def fill(self, sentence, **more):
        sentence = self.secret(sentence)
        first = {}
        for role, owner in re.findall(r"\{(\w+)\}('s)?", sentence):
            first.setdefault(role, owner)
        self.owners = {role for role, owner in first.items() if owner}
        return _sentences(sentence.format(**self.names, **self.words, **more))

    def part(self, phrase):
        """A phrase for the middle of a sentence."""
        return self.secret(phrase).format(**self.names, **self.words)

    def say(self, options, **more):
        """One of the sentences filled in, with He or She instead of a name
        that began the sentence before it, when only one person was in that."""
        sentence = self.secret(self.rng.choice(list(options)))
        found = re.match(r"\{(\w+)\} ", sentence)
        people = {role for role in re.findall(r"\{(\w+)", sentence) if role in self.names and "full" in self.rows[role]}
        if found and self.alone == found.group(1) and not self.rumour and " and {" not in sentence[:40]:
            sentence = f"{{{found.group(1)}.He}} " + sentence[found.end():]
            self.alone = None
        else:
            # A paragraph does not go on with He and She for ever.
            self.alone = found.group(1) if found and people == {found.group(1)} else None
        return self.fill(sentence, **more)

    def by_traits(self, pool, role):
        """A line for one of the person's trait families, else "any"."""
        families = [f for f in self.town.mind(self.cast[role][1])["families"] if f in pool]
        if not families or self.rng.random() < ANY_CHANCE:
            return self.say(pool["any"])
        # The strongest traits come first and count more.
        return self.say(pool[weighted_choice(self.rng, {f: 1 / (k + 1) for k, f in enumerate(dict.fromkeys(families))})])

    def by_moral(self, pool, role):
        """A line for one of the traits of the person's alignment, None
        without one."""
        able = [slug for slug in self.town.mind(self.cast[role][1])["moral"] if slug in pool]
        return self.say(pool[self.rng.choice(able)]) if able else self.say(pool["any"]) if "any" in pool else None


def relation(town, index, other):
    """A key of hook_people.RELATIONS: what one is to the other, or None.
    The other may be dead."""
    one, two = town.people[index], town.people.get(other) or town.dead[other]
    if two["partner"] == index:
        return "courting" if one["marital"] == "courting" else "partner"
    if index in (two.get("mother"), two.get("father")):
        return "father" if one["male"] else "mother"
    if other in (one["mother"], one["father"]):
        return "son" if one["male"] else "daughter"
    if {one["mother"], one["father"]} & {two.get("mother"), two.get("father")} - {None}:
        return "brother" if one["male"] else "sister"
    if one["household"] is not None and one["household"] == two.get("household"):
        return "household"
    if one["work"] and one["work"] == two.get("work"):
        return "work"
    return next((category for who, category, _s in town.ties(index) if who == other and category in ("close", "amicable")),
                None)


def reward_of(wealth, offered):
    """A round sum a person of that wealth offers."""
    low, high = REWARD_LIMITS
    amount = min(max(wealth * REWARD_SHARE * offered, low), high)
    step = 1 if amount < 10 else 5 if amount < 50 else 10 if amount < 200 else 50
    return max(int(amount // step) * step, low)


def _witness(town, rng, found, used):
    """Someone who knows something about the culprit: (index, tie)."""
    culprit = found["cast"]["culprit"][1]
    person = town.people[culprit]
    taken = used | {key for kind, key in found["cast"].values() if kind == "person"}
    able = {}
    for other, category, _source in town.ties(culprit):
        able[other] = category
    for other in town.homes.get(person["household"], ()) if person["household"] is not None else ():
        able[other] = "household"
    if person["work"]:
        staff = town.businesses[person["work"]]["staff"]
        for other in staff if len(staff) <= 30 else staff[:30]:
            able.setdefault(other, "work")
    if person["partner"] is not None and person["marital"] == "married":
        able[person["partner"]] = "partner"
    free = [i for i in sorted(able) if i in town.people and i not in taken]
    if free and rng.random() < 0.85:
        chosen = rng.choice(free)
        return chosen, able[chosen]
    anyone = sorted(i for i in town.people if i not in taken and i not in able and i != culprit)
    if anyone:
        return rng.choice(anyone), "citizen"
    return (free[0], able[free[0]]) if free else None


def write(town, kind, found, rng, used=()):
    """One hook as {"kind", "title", "situation", "truth", "clue", "stakes",
    "rumours": [{"text", "verdict", "where", "place", "dc"}], "cast"}. A
    rumour's "where" is a phrase, "place" the role of the business it is
    heard at ("" for none)."""
    words, cast = people_words, dict(found["cast"])
    witness = _witness(town, rng, found, set(used))
    if witness:
        found["cast"]["witness"] = cast["witness"] = ("person", witness[0])
    w = _Writer(town, rng, found)
    culprit, seeker = town.people[cast["culprit"][1]], town.people[cast["seeker"][1]]
    moral, seeker_moral = moral_of(culprit), moral_of(seeker)
    truths = getattr(kind, moral) or kind.neutral or kind.evil or kind.good

    title = w.say(kind.titles)
    situation = [w.say(kind.scenes)]
    w.known = set()  # whom the scene did not name is introduced later
    # Whom it is about; the other kinds say themselves what the two are.
    about = [role for role in ("victim", "suspect", "rival", "culprit") if role in cast] if kind.key in RELATED else []
    for role in about:
        tie = relation(town, cast["seeker"][1], cast[role][1])
        if tie:
            situation.append(w.say([words.RELATIONS[tie].replace("{one}", f"{{{role}}}")]))
            break
    situation.append(w.by_traits(words.ASKING, "seeker"))
    purse = "poor" if seeker["wealth"] < POOR else "rich" if seeker["wealth"] >= RICH else "ordinary"
    offers = words.OFFERS[purse]
    if purse == "ordinary" and seeker_moral != "neutral":
        offers = words.OFFERS_GOOD if seeker_moral == "good" else words.OFFERS_EVIL
    situation.append(w.say(offers, reward=reward_of(seeker["wealth"], rng.uniform(0.7, 1.3))))

    core = rng.choice(list(truths))
    w.alone = None
    truth = [w.say([core.lstrip("~")])]
    mind = town.mind(cast["culprit"][1])
    if core.startswith("~"):
        # They are not behind it, or did nothing to be sorry for.
        truth.append(w.by_traits(words.HELPING, "culprit"))
    elif moral == "evil":
        truth.append(w.by_moral(words.MOTIVES_EVIL, "culprit"))
        if rng.random() < FACE_CHANCE:
            truth.append(w.say(words.FACE_HIDDEN if mind["hidden"] else words.FACE_OPEN))
        if mind["hidden"] and mind["secrets"] and rng.random() < SECRET_CHANCE:
            truth.append(w.say(words.SECRET, secret=rng.choice(mind["secrets"])))
        truth.append(w.say(words.CAUGHT_EVIL[law_of(culprit)]))
    else:
        truth.append(w.by_moral(words.MOTIVES_GOOD, "culprit") if moral == "good"
                     else w.by_traits(words.MOTIVES_NEUTRAL, "culprit"))
        truth.append(w.by_traits(words.CAUGHT, "culprit"))
    if seeker_moral == "evil" and kind.key != "blackmail":
        truth.append(w.by_moral(words.SEEKER_TRUTH, "seeker"))

    clue, w.alone = [], None
    if witness:
        clue.append(w.say(words.WITNESS_TIES[witness[1]], clue=w.part(rng.choice(kind.clues))))
        manner = moral_of(town.people[witness[0]])
        clue.append(w.by_moral(words.WITNESS_EVIL, "witness") if manner == "evil"
                    else w.say(words.WITNESS_GOOD) if manner == "good" and rng.random() < 0.5
                    else w.by_traits(words.WITNESS, "witness"))
    stakes = w.fill("If nobody does anything, " + rng.choice(kind.stakes))

    w.rumour = True
    rumours = [("true", w.say(kind.true)), ("false", w.say(kind.false))]
    if rng.random() < HALF_CHANCE:
        rumours.insert(1, ("half", w.say(kind.half)))
    rows = []
    for position, (verdict, text) in enumerate(rumours):
        place, where = _heard(town, rng)
        role = f"rumour{position}" if place else ""
        if place:
            cast[role] = ("business", place)
        rows.append({"text": text, "verdict": verdict, "where": where, "place": role, "dc": rng.randint(*DCS[verdict])})
    rng.shuffle(rows)
    return {"kind": kind.key, "title": title, "situation": " ".join(filter(None, situation)),
            "truth": " ".join(filter(None, truth)), "clue": " ".join(filter(None, clue)), "stakes": stakes,
            "rumours": rows, "cast": cast}


def _heard(town, rng):
    """(business key or None, phrase): where a rumour is told."""
    types = sorted({b["type"] for b in town.businesses.values()} & set(HEARD))
    if not types or rng.random() < 0.25:
        return None, rng.choice(HEARD_ANYWHERE)
    chosen = weighted_choice(rng, {t: 4 if t in ("taverns-restaurants", "inns", "beer-sellers") else 1 for t in types})
    able = sorted(key for key, b in town.businesses.items() if b["type"] == chosen)
    heard = rng.choice(able)
    return heard, HEARD[chosen]


def draw_hooks(town, count=None, draw=0, used=(), kinds=()):
    """The town's hooks, as write() gives them. count: how many (default: by
    size); draw: another number gives others; used: people who are in hooks
    already; kinds: the hooks there are already."""
    used = set(used)
    rng = make_rng(town.seed, "hooks", draw)
    weights = {}
    for key, (_cast, weight, tags) in CASTING.items():
        here = [tags[tag] for tag in tags if tag in town.tags]
        weights[key] = max([weight, *here]) if here else weight
    # One fixed luck per kind, bent by its weight: the likelier come first.
    order = sorted(weights, key=lambda key: -(rng.random() ** (1 / weights[key])))
    count = HOOKS_BY_SIZE.get(town.size, 5) if count is None else count
    present = list(kinds)
    hooks = []
    # At first few of one group and no kind twice; then whatever is possible.
    total = count + len(present)
    for most, twice in ((max(2, total // 3), False), (total, False), (total, True)):
        for key in order:
            if len(hooks) >= count:
                return hooks
            group = [k for k in present if k in KINDS and KINDS[k].group == KINDS[key].group]
            if (key in present and not twice) or (len(group) >= most and not twice):
                continue
            try:
                found = CASTING[key][0](Caster(town, make_rng(town.seed, "hook cast", draw, key, len(present)), used))
            except NoCast:
                continue
            hook = write(town, KINDS[key], found, make_rng(town.seed, "hook text", draw, key, len(present)), used)
            used |= {index for kind, index in hook["cast"].values() if kind == "person"}
            present.append(key)
            hooks.append(hook)
    return hooks

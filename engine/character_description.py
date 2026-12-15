"""A person's character: traits drawn from their personality type and life,
and a short description written from them. Pure Python, no Django.

The steps (docs/generator-design.md, "Character descriptions"):
0. the alignment gives the first traits (two for good or evil, one for law
   or chaos), and everything after has to fit them;
1. the four letters of the type (engine/personality.py) give four trait pools
   (engine/personality_traits.py POOLS);
2. two core traits per letter, then one or two secondary traits per letter;
3. none to two contradictions: traits of an opposite letter;
4. along the way: no trait twice, no opposed traits, a second trait of the
   same family is rare, and the person's background (race, class, work,
   wealth, alignment, age, scores, ties, home) shifts the chances;
5. the profile lists all of them; the text tells only some, so that it reads
   like a portrait and not like a list, with facts of the person's life
   (engine/character_wording.py).

Everything follows from the seed, the person's number and the facts given,
so nothing is stored. Every trait has its own fixed random number per person
and the weights only bend it: when one fact changes (a raise, a new friend),
most traits stay as they were.
"""
import re

from .character_wording import (
    AGE, CLASS, CONTRASTS, EVIL_AGE, EVIL_CLASS, EVIL_CONFIDANT, EVIL_HOME, EVIL_OFFICE, EVIL_SECRET, EVIL_WORK,
    FAITH, FOE, FRIEND, GOOD_CONFIDANT, GOOD_OFFICE, GOOD_SECRET, GOOD_WORK, HOME, OFFICE, OPENINGS, SECRETS,
    USUAL, WEALTH, WORK,
)
from .personality import is_code
from .personality_traits import (
    ALIGNMENT_COUNT, ALIGNMENT_POOLS, ANTONYMS, BACKGROUND, EVIL_REDEEMING, NEVER, OPPOSED_FAMILIES, POOLS,
    SLANTS, TRAITS,
)
from .rng import make_rng

SAME_FAMILY = 0.12           # a trait whose family the person already has
FACTOR_LIMITS = (0.05, 5.0)  # the background's product for one trait
SECONDARY_TWO = 0.5          # chance of a second secondary trait per letter
CONTRADICTIONS = ((0, 0.3), (1, 0.5), (2, 0.2))  # (how many, chance)
TELL_SECOND = 0.6            # chance that the text tells two traits of a letter

# Hiding one's good or evil: the chance, how much each telling trait shifts
# it, and the limits.
HIDES = {"evil": 0.5, "good": 0.3}
HIDES_SHIFT, HIDES_LIMITS = 0.12, (0.05, 0.9)
SECRETIVE = {"private", "reserved", "discreet", "unobtrusive", "reticent", "harmony-seeking", "tactful", "deceitful",
             "treacherous", "cautious", "approachable", "selectively-sociable", "reservedly-affectionate"}
OPEN = {"expressive", "blunt", "unguarded", "demonstrative", "attention-seeking", "confrontational", "opinionated",
        "candid", "talkative"}
CANNOT_HIDE = {"domineering", "threatening", "violent", "authoritarian"}
CONFIDANT = 0.4              # chance that someone close knows or suspects

POOR, COMFORTABLE, RICH = 65, 500, 4000  # wealth in gp: below, from, from

RACE_ADJECTIVES = {"dwarf": "dwarven", "elf": "elven", "gnome": "gnomish", "half-elf": "half-elven"}


# --- Drawing the traits ----------------------------------------------------
def wealth_band(wealth):
    if wealth is None:
        return None
    if wealth < POOR:
        return "poor"
    return "rich" if wealth >= RICH else "comfortable" if wealth >= COMFORTABLE else None


def alignment_sides(alignment):
    """The sides of an alignment: "CE" -> ["evil", "chaotic"], "N" -> []."""
    if not alignment or alignment == "N":
        return []
    sides = [{"G": "good", "E": "evil"}.get(alignment[-1]), {"L": "lawful", "C": "chaotic"}.get(alignment[0])]
    return [side for side in sides if side]


def background_facts(person):
    """The (kind, value) facts of BACKGROUND that hold for a person (see
    describe for the dict)."""
    found = [("race", person.get("race")), ("class", person.get("class")), ("work", person.get("category")),
             ("wealth", wealth_band(person.get("wealth"))), ("home", person.get("marital")),
             ("age", {"adult": "adult", "old": "old", "venerable": "old"}.get(person.get("age_group")))]
    for side in alignment_sides(person.get("alignment")):
        found.append(("moral" if side in ("good", "evil") else "law", side))
    for ability, score in sorted((person.get("scores") or {}).items()):
        if score <= 8:
            found.append(("score", f"low-{ability}"))
        elif score >= 14:
            found.append(("score", f"high-{ability}"))
    if person.get("close", 0) + person.get("amicable", 0) >= 4:
        found.append(("ties", "friends"))
    if person.get("adverse", 0) + person.get("hostile", 0) >= 4:
        found.append(("ties", "enemies"))
    if person.get("children"):
        found.append(("home", "parent"))
    if person.get("office"):
        found.append(("office", "holder"))
    if person.get("owner"):
        found.append(("owner", "owner"))
    return [fact for fact in found if fact in BACKGROUND]


def background_factor(trait, found):
    """How much the person's background favours a trait."""
    factor = 1.0
    for fact in found:
        shifts = BACKGROUND[fact]
        factor *= shifts.get(trait.slug, 1)
        if trait.family != trait.slug:
            factor *= shifts.get(trait.family, 1)
    return min(max(factor, FACTOR_LIMITS[0]), FACTOR_LIMITS[1])


def antonyms(a, b):
    """Direct opposites: not even together as a contradiction."""
    return frozenset((a.slug, b.slug)) in ANTONYMS


def opposed(a, b):
    """Two traits that cannot both be a person's own."""
    return antonyms(a, b) or frozenset((a.family, b.family)) in OPPOSED_FAMILIES


def _draw(rng, pool, count, taken, found, refuse, never=()):
    """Up to `count` traits of a pool, weighted, without those refused."""
    luck = {slug: rng.random() for slug in pool}  # one fixed number per trait
    chosen = []
    while len(chosen) < count:
        have = taken + chosen
        families = [trait.family for trait in have]
        best, best_key = None, -1.0
        for slug in pool:
            trait = TRAITS[slug]
            if slug in never or trait in have or any(refuse(trait, other) for other in have):
                continue
            weight = background_factor(trait, found) * SAME_FAMILY ** families.count(trait.family)
            key = luck[slug] ** (1 / weight)
            if key > best_key:
                best, best_key = trait, key
        if best is None:
            break
        chosen.append(best)
    return chosen


def choose_traits(seed, index, code, person):
    """The person's traits: {"alignment": [Trait], "core": {letter: [Trait]},
    "secondary": {...}, "contradictions": [(letter of their own it goes
    against, Trait)]}."""
    facts = background_facts(person)
    taken, found = [], {"alignment": [], "core": {}, "secondary": {}, "contradictions": []}
    sides = alignment_sides(person.get("alignment"))
    never = {slug for side in sides for slug in NEVER[side]}
    for side in sides:
        # Law and chaos look different in an evil person.
        pool = ALIGNMENT_POOLS[f"{side} evil" if "evil" in sides and side != "evil" else side]
        rng = make_rng(seed, "character", index, "alignment", side)
        found["alignment"] += _draw(rng, pool, ALIGNMENT_COUNT.get(side, 1), list(found["alignment"]), facts, opposed)
    taken += found["alignment"]
    numbers = make_rng(seed, "character", index, "counts")
    for kind in ("core", "secondary"):
        for letter in code:
            count = 2 if kind == "core" else 1 + (numbers.random() < SECONDARY_TWO)
            rng = make_rng(seed, "character", index, kind, letter)
            found[kind][letter] = _draw(rng, POOLS[letter][kind], count, taken, facts, opposed, never)
            taken += found[kind][letter]
    roll, count = numbers.random(), 0
    for count, chance in CONTRADICTIONS:
        roll -= chance
        if roll < 0:
            break
    letters = list(code)
    numbers.shuffle(letters)
    if "evil" in sides:
        never |= set(SLANTS["evil"]) - EVIL_REDEEMING
    for letter in letters[:count]:
        rng = make_rng(seed, "character", index, "contradiction", letter)
        for trait in _draw(rng, POOLS[letter]["contradictory"], 1, taken, facts, antonyms, never):
            found["contradictions"].append((letter, trait))
            taken.append(trait)
    # Some of their own traits have another meaning in someone good or evil; a
    # contradiction is meant as it says.
    for side in sides:
        for kind in ("core", "secondary"):
            for letter, traits in found[kind].items():
                found[kind][letter] = [SLANTS.get(side, {}).get(trait.slug, trait) for trait in traits]
    return found


def hides(seed, index, traits, person):
    """Whether someone good or evil keeps it from the people around them."""
    side = next((s for s in alignment_sides(person.get("alignment")) if s in HIDES), None)
    if side is None or any(t.slug in CANNOT_HIDE for t in traits["alignment"]):
        return False
    slugs = {t.slug for t in traits["alignment"]} | {t.slug for _letter, t in traits["contradictions"]}
    slugs |= {t.slug for kind in ("core", "secondary") for group in traits[kind].values() for t in group}
    chance = HIDES[side] + HIDES_SHIFT * (len(slugs & SECRETIVE) - len(slugs & OPEN))
    return make_rng(seed, "character", index, "hides").random() < min(max(chance, HIDES_LIMITS[0]), HIDES_LIMITS[1])


# --- Writing ---------------------------------------------------------------
def _article(words):
    start = words.lower()
    if start.startswith(("uni", "use", "usu", "eu", "one")):
        return f"a {words}"
    if start.startswith(("hour", "honest", "heir")):
        return f"an {words}"
    return f"{'an' if start[:1] in tuple('aeiou') else 'a'} {words}"


def _capital(text):
    return text[:1].upper() + text[1:]


class _Writer:
    """Fills in the sentences of one person, with a fixed choice of wording
    per subject, and names the person now and then instead of He/She."""

    def __init__(self, seed, index, person):
        self.seed, self.index = seed, index
        he, him, his = ("he", "him", "his") if person.get("male") else ("she", "her", "her")
        self.given = person.get("given") or person.get("full") or ""
        trade = (person.get("profession") or "").lower()
        office = person.get("office") or ""
        self.words = {
            "he": he, "him": him, "his": his, "himself": f"{him}self", "He": _capital(he), "His": _capital(his),
            "trade": trade, "a_trade": _article(trade) if trade else "",
            "office": f"the {office.lower()}" if office else "",
            **{key: person.get(key) or "" for key in ("full", "friend", "foe", "partner", "deity")}}
        # Who would know their secrets: a living partner, else a close friend.
        self.words["confidant"] = (self.words["partner"] if person.get("marital") in ("married", "courting") else ""
                                   ) or self.words["friend"]
        self.run = 0  # how many sentences in a row began with He/She

    def rng(self, *subject):
        return make_rng(self.seed, "character text", self.index, *subject)

    def fill(self, sentence, **more):
        return sentence.format(**self.words, **more)

    def say(self, sentence, opening=False):
        """A sentence filled in. The person is named instead of the first
        pronoun when it opens a paragraph or after three sentences with He/She."""
        starts = sentence.startswith("{He} ")
        if opening or (starts and self.run >= 3):
            sentence = re.sub(r"\{(he|him|his)\}", lambda m: self.given + "'s" * (m.group(1).lower() == "his"),
                              sentence, count=1, flags=re.I)
            starts = False
        self.run = self.run + 1 if starts else 0
        return self.fill(sentence)

    def choose(self, options, *subject):
        return self.rng(*subject).choice(options)

    def phrase(self, trait):
        return self.choose(trait.phrases, trait.slug)


def _noun(person):
    """"dwarven miller"; without a trade the class, or the race alone."""
    race = person.get("race") or ""
    race_name = (person.get("race_name") or race).lower()
    trade = (person.get("profession") or "").lower()
    if not trade and person.get("class") not in (None, "", "commoner", "expert"):
        trade = "noble" if person["class"] == "aristocrat" else (person.get("class_name") or "").lower()
    if trade:
        return f"{RACE_ADJECTIVES.get(race, race_name)} {trade}".strip()
    if race == "human" or not race_name:
        return "man" if person.get("male") else "woman"
    return race_name


def _touches(person, code, hidden=False):
    """The sentences about the person's life that their facts allow:
    {name: (weight, part of the text, sentences)}. hidden: they hide that
    they are good or evil."""
    sides = alignment_sides(person.get("alignment"))
    # Hidden good does not show at work; hidden evil does only to the reader.
    good, evil = "good" in sides and not hidden, "evil" in sides
    home = EVIL_HOME if evil else HOME
    touches = {}
    if person.get("category") in WORK and person.get("profession"):
        touches["work"] = (6 if good or evil else 3, "work",
                           EVIL_WORK[person["category"]][:1 if hidden else None] if evil
                           else GOOD_WORK[person["category"]] if good
                           else WORK[person["category"]][code[3]])
    if person.get("class") in CLASS and not (evil and hidden and person["class"] in EVIL_CLASS):
        touches["class"] = (2, "work", (EVIL_CLASS if evil and person["class"] in EVIL_CLASS else CLASS)[person["class"]])
    if person.get("office"):
        touches["office"] = (3, "work", EVIL_OFFICE if evil else GOOD_OFFICE if good else OFFICE[code[3]])
    if person.get("friend"):
        touches["friend"] = (2, "people", FRIEND[code[0]])
    if person.get("foe"):
        touches["foe"] = (2, "people", FOE[code[2]])
    if person.get("partner") and person.get("marital") in HOME:
        touches["home"] = (1.5, "people", home[person["marital"]])
    if person.get("children"):
        touches["children"] = (1, "people", home["parent"])
    if person.get("deity"):
        touches["faith"] = (2, "end", FAITH["devout"]) if person.get("devout") else (0.6, "end", FAITH["lay"])
    band = wealth_band(person.get("wealth"))
    # An adventurer's wealth is mostly gear: it says nothing about the purse.
    if band and person.get("npc_class"):
        touches["wealth"] = (1, "end", WEALTH[band])
    if person.get("age_group") in ("old", "venerable"):
        touches["age"] = (1.5, "end", EVIL_AGE[:1 if hidden else None] if evil else AGE)
    return touches


def character(seed, index, code, person):
    """What a plot hook needs to know of a person (engine/hooks.py), the same
    as describe tells: {"moral": [slugs of the alignment traits], "families":
    [trait families, core traits first], "hidden", "secrets": [what they do
    in secret, as the text says it]}. person: see describe."""
    if not is_code(code):
        return {"moral": [], "families": [], "hidden": False, "secrets": []}
    traits = choose_traits(seed, index, code, person)
    hidden = hides(seed, index, traits, person)
    writer = _Writer(seed, index, person)
    return {
        "moral": [trait.slug for trait in traits["alignment"]],
        "families": [trait.family for kind in ("core", "secondary") for letter in code for trait in traits[kind][letter]],
        "hidden": hidden,
        "secrets": [writer.fill(writer.choose(SECRETS[trait.slug], "secret", trait.slug))
                    for trait in traits["alignment"][:2]] if hidden else [],
    }


def describe(seed, index, code, person):
    """The character of one person, or None without a valid type.

    person: what is known of them (world/character_description.py facts), all
    of it optional: "full", "given", "male", "race", "race_name", "class",
    "class_name", "npc_class", "profession", "category", "wealth",
    "alignment", "age_group", "scores" ({"int": 12}), "owner", "office",
    "marital", "partner", "children", "deity", "devout", "friend", "foe", and
    the counts "close", "amicable", "adverse", "hostile".

    Returns {"paragraphs": [text], "profile": [{"letter", "core": [Trait],
    "secondary": [Trait]}], "alignment": [Trait], "hidden": whether they hide
    being good or evil, "contradictions": [Trait]}."""
    if not is_code(code):
        return None
    traits = choose_traits(seed, index, code, person)
    writer = _Writer(seed, index, person)
    rng = writer.rng("plan")

    # The opening line takes its two adjectives from core traits; the text
    # tells one or two other traits per letter.
    first, second = rng.sample([rng.choice(traits["core"][letter]) for letter in code], 2)
    # Someone good or evil shows it in the opening line, unless they hide it:
    # then the opening line is what others think of them.
    moral = list(traits["alignment"])
    hidden = hides(seed, index, traits, person)
    sides = alignment_sides(person.get("alignment"))
    if hidden:
        seem = [TRAITS.get(trait.slug, trait).adjective for trait in (first, second)]
        first, second = (trait._replace(adjective=word) for trait, word in zip((first, second), seem))
    elif {"good", "evil"} & set(sides):
        second = moral.pop(1)
    told = {}
    for letter in code:
        rest = [t for t in traits["core"][letter] + traits["secondary"][letter] if t.slug not in (first.slug, second.slug)]
        told[letter] = rest[:1 + (rng.random() < TELL_SECOND)]

    # The touches of life: two to four, the likelier ones first.
    touches = _touches(person, code, hidden)
    luck = {name: writer.rng("touch", name).random() ** (1 / touches[name][0]) for name in touches}
    chosen = sorted(luck, key=luck.get, reverse=True)[:rng.randint(2, 4)]
    # In this order: work, people, the rest.
    chosen = [name for part in ("work", "people", "end") for name in touches
              if name in chosen and touches[name][1] == part]

    noun = _noun(person)
    opening = writer.fill(rng.choice(OPENINGS), first=first.adjective, second=second.adjective,
                          a_first=_article(first.adjective), noun=noun, a_noun=_article(noun))
    # First paragraph: what they are like. Second: what does not fit, and their life.
    paragraphs = [[opening], []]
    if hidden:
        wicked = "evil" in sides
        secret = writer.choose(EVIL_SECRET if wicked else GOOD_SECRET, "secret")
        for key in ("first", "second"):
            secret = secret.replace(f"{{{key}}}", writer.choose(SECRETS[moral[0].slug], "secret", moral[0].slug))
            moral.pop(0)
        paragraphs[0].append(writer.say(secret))
        if writer.words["confidant"] and writer.rng("confidant").random() < CONFIDANT:
            paragraphs[0].append(writer.say(writer.choose(EVIL_CONFIDANT if wicked else GOOD_CONFIDANT, "who knows")))
    if moral:
        paragraphs[0].append(writer.say("{He} " + ", and ".join(map(writer.phrase, moral)) + "."))
    for letter in code:
        paragraphs[0].append(writer.say("{He} " + ", and ".join(map(writer.phrase, told[letter])) + "."))
    frames = rng.sample(CONTRASTS, 2)
    for letter, trait in traits["contradictions"]:
        sentence = frames.pop().replace("{usual}", USUAL[letter]).replace("{other}", writer.phrase(trait))
        paragraphs[1].append(writer.say(sentence, opening=not paragraphs[1]))
    for name in chosen:
        paragraphs[1].append(writer.say(writer.choose(touches[name][2], name), opening=not paragraphs[1]))

    return {
        "paragraphs": [" ".join(lines) for lines in paragraphs if lines],
        "profile": [{"letter": letter, "core": traits["core"][letter], "secondary": traits["secondary"][letter]}
                    for letter in code],
        "alignment": traits["alignment"], "hidden": hidden,
        "contradictions": [trait for _letter, trait in traits["contradictions"]],
    }

"""What only a cult needs of world/outbreaks.py: its faith and settings, who
leads it, whom its members are friends with, and making its faith real. The
rules of its growth are in engine/cult.py; its days are weeks."""
from collections import defaultdict

from engine import cult as engine
from engine.character_description import POOR
from engine.rng import make_rng
from rules.models import Alignment, CharacterClass, Deity

from .character_description import DEVOUT
from .models import MarkKind, MaritalStatus, Outbreak, Person, Relationship
from .outbreaks import HOLY, begin, has_people, number, on_day, start_of
from .relationships import society

FRIENDS = (Relationship.Category.CLOSE, Relationship.Category.AMICABLE)
FRIENDS_LIMIT = 20_000  # above so many people only the friendships already stored count
LEADERS = 10            # a leader is drawn from so many of the most able


def clean_cult(row):
    """{"deity", "deity_name", "cause", "alignment"} from a form; a deity that
    does not exist is none, and the alignment is the deity's if left out."""
    deity = Deity.objects.filter(slug=row.get("deity") or "").first()
    alignment = row.get("alignment")
    if alignment not in Alignment.values:
        alignment = deity.alignment if deity else Alignment.NEUTRAL_EVIL
    return {"deity": deity.slug if deity else "", "deity_name": deity.name if deity else "",
            "cause": str(row.get("cause") or "").strip()[:200], "alignment": str(alignment)}


def clean_settings(row):
    """A cult's settings from a form, every number within its limits."""
    spread, measures = row.get("spread") or {}, row.get("measures") or {}
    dc = begin(row.get("dc"), 40)
    return {
        "weeks": int(number(row.get("weeks"), 52, 1, engine.WEEKS_MOST)), "dc": max(5, dc) if dc else None,
        "secrecy": number(row.get("secrecy"), 50, 0, 100), "watch": number(row.get("watch"), 2, 0, 1000),
        "temples": begin(row.get("temples"), 1_000_000),  # how many preach against it, None: all
        "source_days": int(number(row.get("source_days"), 4, 1, engine.WEEKS_MOST)),
        "source_people": number(row.get("source_people"), 5, 0, 1000),
        "spread": {c: number(spread.get(c), engine.SPREAD[c], 0, 100 if c in engine.CLOSE_CIRCLES else 10)
                   for c in engine.CIRCLES},
        "measures": {m: begin(measures.get(m), engine.WEEKS_MOST) for m in engine.MEASURES}}


def temples(settlement):
    """How many shrines, chapels and temples there are; None where the people
    and businesses are not generated."""
    if not has_people(settlement):
        return None
    return settlement.businesses.filter(business_type__slug__in=HOLY).count()


def engine_settings(outbreak):
    """A cult's settings as the engine takes them: the temples that preach as
    the share of the people who hear them."""
    total, preaching = temples(outbreak.settlement), outbreak.settings.get("temples")
    hearing = 1 if total is None else 0 if not total else 1 if preaching is None else min(1, preaching / total)
    return {**outbreak.settings, "hearing": hearing}


def suggested(settlement):
    """What this town would do of itself: {"measures", "watch"}."""
    values = settlement.effective_parameters
    return {"measures": engine.usual_measures(values, settlement.tag_set, temples(settlement) != 0),
            "watch": engine.watch_strength(settlement.population, values["militarization"])}


def some_leader(settlement, cult, seed):
    """(kind, key) of a fitting start: one of the most able and persuasive of
    those nearest to the cult's alignment. Without people, a district."""
    rng = make_rng(seed, "start")
    if not has_people(settlement):
        numbers = list(settlement.districts.order_by("number").values_list("number", flat=True))
        return (MarkKind.DISTRICT, str(rng.choice(numbers))) if numbers else None
    rows = sorted((engine.alignment_steps(alignment, cult["alignment"]), -(level // 2 + charisma // 2), index)
                  for index, alignment, level, charisma in settlement.people.values_list(
                      "index", "alignment", "level", "cha_score"))
    return (MarkKind.PERSON, str(rng.choice(rows[:LEADERS])[2] + 1)) if rows else None


# --- The outcome -------------------------------------------------------------------------------

def _friends(settlement):
    """A function: index -> the indexes of those a person is friends with. The
    stored relationships, for anyone else the ones they would get."""
    related = set(settlement.people.filter(related=True).values_list("index", flat=True))
    stored, known = defaultdict(list), {}
    for index, other in Relationship.objects.filter(person__settlement=settlement, category__in=FRIENDS).order_by(
            "pk").values_list("person__index", "other__index"):
        stored[index].append(other)
    found = None

    def friends(index):
        nonlocal found
        if index in related:
            return stored.get(index, ())
        if settlement.population > FRIENDS_LIMIT:
            return ()
        if index not in known:
            found = found or society(settlement)
            known[index] = [other for other, category, _source in found.relationships(index) if category in FRIENDS]
        return known[index]
    return friends


def simulate(outbreak, people):
    """(the adults, the outcome). people: from outbreaks.gather."""
    settlement = outbreak.settlement
    adults = {}
    for (index, level, charisma, alignment, deity, slug, job, wealth, status, code) in settlement.people.order_by(
            "index").values_list("index", "level", "cha_score", "alignment", "deity__slug", "character_class__slug",
                                 "profession__category", "wealth_gp", "marital_status", "personality__code"):
        adults[index] = {
            **people[index], "level": level, "cha": charisma, "alignment": alignment, "deity": deity or "",
            "devout": slug in DEVOUT or job == "religious", "poor": wealth < POOR,
            "bereaved": status == MaritalStatus.WIDOWED, "personality": code}
    for person in adults.values():
        person["family"] = [other for other in person["family"] if other in adults]
    return adults, engine.simulate(outbreak.seed, adults, outbreak.cult, engine_settings(outbreak),
                                   start_of(settlement, outbreak, adults), _friends(settlement))


# --- Making it real -----------------------------------------------------------------------------

def convert(outbreak, found, day):
    """Called by outbreaks.apply_day. Members and fanatics of that week follow
    the cult's deity, if it has one; fanatics also take its alignment, if
    their classes allow it. Clerics, paladins and others whose class powers
    come from their faith keep both. Returns how many people changed; 0 also
    if the cult has not reached anyone yet, and then it is not real."""
    settlement, cult = outbreak.settlement, outbreak.cult
    deity = Deity.objects.filter(slug=cult["deity"]).first() if cult["deity"] else None
    allowed = dict(CharacterClass.objects.values_list("slug", "allowed_alignments"))
    reached = on_day(found, day)
    if not reached:
        return 0
    states = {event[0]: state for event, state in reached if state in ("member", "fanatic")}
    before, changed = {}, []
    for person in settlement.people.select_related("character_class").only(
            "pk", "index", "deity", "alignment", "class_levels", "character_class__slug"):
        state = states.get(person.index)
        classes = {step["class"] for step in person.class_levels or ()}
        if person.character_class:
            classes.add(person.character_class.slug)
        if not state or classes & DEVOUT:
            continue
        old = {}
        if deity and person.deity_id != deity.pk:
            old["deity_id"], person.deity_id = person.deity_id, deity.pk
        if state == "fanatic" and person.alignment != cult["alignment"] and all(
                not allowed.get(slug) or cult["alignment"] in allowed[slug] for slug in classes):
            old["alignment"], person.alignment = person.alignment, cult["alignment"]
        if old:
            before[str(person.index)] = old
            changed.append(person)
    Person.records.bulk_update(changed, ["deity", "alignment"], batch_size=500)
    outbreak.applied = {"day": day, "count": len(changed), "people": before, "offices": {}, "businesses": {}}
    Outbreak.objects.filter(pk=outbreak.pk).update(applied=outbreak.applied)
    return len(changed)

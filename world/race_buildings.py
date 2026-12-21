"""The buildings of the peoples on the pages: the stage a building has
reached, what it grows into next, and the day's bouts in a fighting pit
(engine/race_buildings.py, engine/bouts.py)."""
from engine.bouts import day_card
from engine.demographics import community_size
from engine.race_buildings import stage_at
from engine.rng import make_rng
from engine.wealth import format_cp

from .models import Person, Presence, StockEntry

BOUTS = {1: 3, 2: 5}      # bouts a day by stage
BOUTS_MOST = 7
FIGHTING_AGES = ("adult", "middle", "middle-aged")
NO_FIGHTERS = ("commoner", "expert", "aristocrat")
PEOPLE_MOST = 400         # so many of the town are asked whether they fight


def stage_of(business):
    """What the page says of a race's building: {"number", "name",
    "description", "race", "next": {"name", "from"} or None}, or None for an
    ordinary business (or a settlement too small for its first stage)."""
    kind, settlement = business.business_type, business.settlement
    if not kind.race_id:
        return None
    size, tags = community_size(settlement.population), settlement.tag_set
    number, stage = stage_at(kind.stages or [], size, tags)
    if not stage:
        return None
    following = next((s for s in kind.stages[number:] if not tags & set(s.get("not_with") or ())), None)
    return {"number": number, "name": stage["name"], "description": stage["description"], "race": kind.race,
            "next": {"name": following["name"], "from": following["from"]} if following else None}


def bouts_of_day(business, day):
    """The bouts of a day (any number from 0) as the page shows them, with
    people of the town: [] for a business without bouts. Worked out each
    time, never stored: the same day always gives the same bouts."""
    listed = {entry["name"]: entry for entry in business.business_type.stock or () if entry.get("bout")}
    if not listed:
        return []
    offers = [{"name": row.name, "description": row.description, "bout": listed[row.name]["bout"],
               "entry": row.price_text}
              for row in business.stock.filter(kind=StockEntry.Kind.EVENT) if row.name in listed]
    if not offers:
        return []
    rows = Person.objects.filter(
        settlement=business.settlement, presence=Presence.RESIDENT, age_group__in=FIGHTING_AGES).exclude(
        character_class=None).exclude(character_class__slug__in=NO_FIGHTERS).order_by("index").values(
        "pk", "index", "given_name", "family_name", "level", "str_score", "int_score", "wis_score", "cha_score",
        "race_id", "race__name", "character_class__name", "character_class__spellcasting",
        "character_class__bab_progression")
    people = []
    for row in rows:
        casting = row["character_class__spellcasting"] or {}
        magic = bool(casting) and not casting.get("caster_level_ratio")
        if not magic and row["character_class__bab_progression"] == "poor":
            continue
        score = row[f"{casting['ability']}_score"] if magic else row["str_score"]
        people.append({"key": row["index"], "level": row["level"], "ability": score, "magic": magic, "row": row})
    # Always the same regulars, more of the building's own people; the
    # better a place is known, the more the experienced fight there.
    stage = stage_of(business)
    renown = stage["number"] - 1 if stage else 0
    regulars = make_rng(business.settlement.seed, "fighters", business.business_type.slug, business.number)
    order = {p["key"]: regulars.random() * (0.4 if p["row"]["race_id"] == business.business_type.race_id else 1)
             / p["level"] ** renown
             for p in people}
    people = sorted(people, key=lambda p: (order[p["key"]], p["key"]))[:max(12, min(PEOPLE_MOST, len(people) // 10))]
    count = BOUTS.get(stage["number"], BOUTS_MOST) if stage else BOUTS[1]
    card = day_card(make_rng(business.settlement.seed, "bouts", business.business_type.slug, business.number, day),
                    offers, people, count)
    for bout in card:
        bout["prize"] = format_cp(bout["prize_cp"])
        bout["teams"] = [{"fighters": [_fighter(f) for f in side], "odds": odds, "won": n == bout["winner"]}
                         for n, (side, odds) in enumerate(zip(bout["sides"], bout["odds"]))]
    return card


def _fighter(fighter):
    if "beast" in fighter:
        return {"name": fighter["beast"], "level": fighter["level"], "about": "", "number": None}
    row = fighter["row"]
    return {"name": f"{row['given_name']} {row['family_name']}".strip() or f"#{row['index'] + 1}",
            "about": f"{row['race__name']}, {row['character_class__name']}", "level": row["level"],
            "number": row["index"] + 1}

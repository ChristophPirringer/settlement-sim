"""A person's looks and portrait (engine/looks.py, engine/portrait.py) from
what is stored about them. Derived each time, never stored; only whether the
owner had the portrait drawn is (Person.has_portrait)."""
from engine import looks as engine
from engine import regalia
from engine.demographics import COMMUNITY_SIZE_NAMES
from engine.portrait import portrait as draw

from .models import Person
from .outbreaks import illness


def _parents(person):
    """{index: (mother's index, father's)} and {index: race} of a person and
    their ancestors."""
    found, races, index_of, rows = {}, {}, {}, {}
    wanted = {person.pk}
    while wanted:
        batch = list(Person.records.filter(pk__in=wanted).values_list("pk", "index", "mother_id", "father_id", "race__slug"))
        for pk, index, mother, father, race in batch:
            races[index] = race
            index_of[pk] = index
            rows[index] = (mother, father)
        wanted = {pk for row in batch for pk in row[2:4] if pk is not None and pk not in index_of}
    for index, both in rows.items():
        found[index] = tuple(index_of.get(pk) for pk in both)
    return found, races


def _perform(person):
    """The subject of the person's best Perform skill: "string" for Perform
    (string instruments), "sing", ...; None without one."""
    ranks = {name: rank for name, rank in (person.skills or {}).items() if name.startswith("Perform (")}
    if not ranks:
        return None
    best = max(sorted(ranks), key=ranks.get)
    return best[len("Perform ("):-1].split()[0]


def has_looks(person):
    """Living adult inhabitants of a race that has looks (all of the Player's Handbook)."""
    return person.is_resident and person.race.slug in engine.RACES


def _town_arms(settlement):
    """The settlement's arms, worked out once per settlement object."""
    if getattr(settlement, "_livery_arms", None) is None:
        from .heraldry import arms_of

        settlement._livery_arms = arms_of(settlement)
    return settlement._livery_arms


def livery(person):
    """The colours a person wears (engine/livery.py): {"arms", "rank"} for a
    member of the watch, {"arms", "office"} for the holder of an official
    position (engine/regalia.py), {"arms", "sign", "rank"} for a member of a
    mercenary company or an adventuring party (engine/org_arms.py), else
    None. Criminals wear nothing that gives them away."""
    from .models import Organization

    if person.organization_id and person.organization.kind == Organization.Kind.WATCH:
        return {"arms": _town_arms(person.settlement), "rank": person.organization_rank}
    office = regalia_of(person)
    if office:
        return {"arms": _town_arms(person.settlement), "office": office}
    if person.organization_id and person.organization.kind in (Organization.Kind.MERCENARIES, Organization.Kind.ADVENTURERS):
        from .organizations import sign_of

        sign = sign_of(person.organization)
        return {"arms": sign["arms"], "sign": sign, "rank": person.organization_rank}
    return None


def regalia_of(person):
    """engine/regalia.choose for the person's offices, None without an
    official one."""
    roles = list(person.offices.values_list("role__slug", flat=True))
    if not roles or regalia.kind_of(roles) is None:
        return None
    settlement = person.settlement
    return regalia.choose(settlement.seed, person.index, roles, COMMUNITY_SIZE_NAMES.index(settlement.size_class),
                          settlement.effective_parameters["wealth"], "capital" in settlement.tag_set)


def _palettes(settlement):
    """{race slug: palette} of the races that have one in the rules data,
    read once per settlement object (engine/looks.py palette_for)."""
    if getattr(settlement, "_palettes", None) is None:
        from rules.models import Race

        settlement._palettes = {slug: palette for slug, palette in Race.objects.values_list("slug", "palette") if palette}
    return settlement._palettes


def looks_of(person, known=None):
    """engine/looks.looks of a living adult inhabitant, else None (also for
    races that have no looks yet)."""
    if not has_looks(person):
        return None
    race, job = person.race, person.profession
    parents, races = _parents(person)
    worn = livery(person)
    return engine.looks(person.settlement.seed, person.index, {
        "race": race.slug, "sex": person.sex, "age": person.age,
        "ages": (race.adulthood_age, race.middle_age, race.old_age, race.venerable_age), "str": person.str_score,
        "class": person.character_class.slug if person.character_class else None, "level": person.level,
        "category": job.category if job else None, "profession": job.slug if job else None, "wealth": person.wealth_gp,
        "items": {entry["slug"] for entry in person.equipment or ()}, "office": person.offices.exists() and not (worn and worn.get("office")),
        "deity": {"slug": person.deity.slug, "name": person.deity.name} if person.deity_id else None,
        "perform": _perform(person), "illness": illness(person), "livery": worn,
        "palettes": _palettes(person.settlement)}, parents, known, races)


def appearance(person):
    """For the person's page: {"height", "weight", "eyes", "hair", "skin",
    "text"}, and for the PDF sheet the short "height_ft", "weight_lb" and
    "hair_word"; None without looks."""
    found = looks_of(person)
    if found is None:
        return None
    return {
        "height": f"{engine.feet(found['inches'])} ({round(found['inches'] * 2.54)} cm)",
        "weight": f"{found['pounds']} lb. ({round(found['pounds'] * 0.4536)} kg)",
        "height_ft": engine.feet(found["inches"]), "weight_lb": f"{found['pounds']} lb.",
        "eyes": found["eye_word"], "hair_word": engine.hair_word(found), "hair": engine.hair_text(found), "skin": found["skin_word"],
        "text": engine.describe(found, person.given_name or f"#{person.number}", person.sex == "male")}


def portrait_svg(person, background=True):
    """The portrait as SVG, None without looks."""
    found = looks_of(person)
    return draw(found, background=background) if found else None


def portrait_picture(person):
    """For the PDF sheet: the portrait as a PIL picture without background,
    None if the owner has not had one drawn."""
    from .portrait_image import picture_of

    svg = portrait_svg(person, background=False) if person.has_portrait else None
    return picture_of(svg) if svg else None

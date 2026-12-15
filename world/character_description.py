"""The character description of an inhabitant (engine/character_description.py):
gathers what is known of the person. Nothing is stored; it is worked out when
the page is opened, so it follows hand edits at once."""
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from engine.character_description import describe
from rules.models import ClassType

from .models import Person, Presence

# What each letter of the type is about, in the profile.
LETTERS = {
    "E": _("Among people (extraverted)"), "I": _("Among people (introverted)"),
    "S": _("Seeing the world (sensing)"), "N": _("Seeing the world (intuitive)"),
    "T": _("Deciding (thinking)"), "F": _("Deciding (feeling)"),
    "J": _("Living (planned)"), "P": _("Living (open)"),
}
DEVOUT = {"cleric", "paladin", "druid", "adept"}


def facts(person, relationships, offices):
    """What engine/character_description.describe needs to know. relationships:
    the person's rows (world/relationships.py), offices: their seats."""
    cls, job = person.character_class, person.profession
    ties = {}
    for row in relationships:
        ties.setdefault(row.category, []).append(row.other.full_name)
    return {
        "full": person.full_name or f"#{person.number}", "given": person.given_name,
        "male": person.sex == "male", "race": person.race.slug, "race_name": person.race.name,
        "class": cls.slug if cls else None, "class_name": cls.name if cls else "",
        "npc_class": bool(cls and cls.class_type == ClassType.NPC),
        "profession": job.name if job else "", "category": job.category if job else None,
        "wealth": person.wealth_gp, "alignment": person.alignment, "age_group": person.age_group,
        "scores": {key: getattr(person, f"{key}_score") for key in ("dex", "con", "int", "wis", "cha")},
        "owner": person.owned_businesses.exists(),
        "office": offices[0].role.name if offices else "",
        "marital": person.marital_status,
        "partner": (person.partner.given_name or person.partner.full_name) if person.partner else "",
        "children": Person.records.filter(Q(mother=person) | Q(father=person), presence=Presence.CHILD).count(),
        "deity": person.deity.name if person.deity else "",
        "devout": bool((cls and cls.slug in DEVOUT) or (job and job.category == "religious")),
        "friend": (ties.get("close") or [""])[0], "foe": (ties.get("hostile") or [""])[0],
        **{category: len(ties.get(category, ())) for category in ("close", "amicable", "adverse", "hostile")},
    }


def character_description(person, relationships, offices):
    """{"paragraphs", "profile": [{"label", "core", "secondary"}],
    "contradictions"} for an adult inhabitant with a personality, else None."""
    if not person.is_resident or not person.personality:
        return None
    found = describe(person.settlement.seed, person.index, person.personality.code,
                     facts(person, relationships, list(offices)))
    for row in (found or {}).get("profile", ()):
        row["label"] = LETTERS[row["letter"]]
    return found

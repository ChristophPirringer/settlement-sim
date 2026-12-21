"""Reset all rules data to the standard data in rules/data/srd/.

The standard data is the SRD plus this tool's own additions (professions,
business types, the extended deity list). What a reset does:
1. Entries that are not in the files (added by hand) are deleted; if any
   settlement still uses one, nothing happens and the caller gets the list.
2. Every entry in the files gets back every value from the file (fields the
   file does not mention go back to their default), its links and its
   weight rules; entries deleted by hand come back.
All in one transaction: it happens completely or not at all.
"""
import io
import json

from django.core.management import call_command
from django.db import transaction
from django.dispatch import Signal

from .management.commands.load_srd import DATA_DIR, SOURCES
from .models import (
    BusinessType,
    CharacterClass,
    Deity,
    Domain,
    Feat,
    Item,
    Disease,
    Familiar,
    Guild,
    PersonalityType,
    PersonalItem,
    Resource,
    DistrictType,
    Profession,
    Race,
    RacialTrait,
    Role,
    Source,
    Spell,
)
from .usage import in_use

# Sent once a reset is stored (desktop/prepare.py listens).
rules_reset = Signal()

# Each kind of entry and the file it comes from, in deletion order (those
# that point to others first).
FILES = [
    (Role, "roles.json"),
    (BusinessType, "businesses.json"),
    (Deity, "deities.json"),
    (Race, "races.json"),
    (CharacterClass, "classes.json"),
    (Domain, "domains.json"),
    (Profession, "professions.json"),
    (Spell, "spells.json"),
    (Feat, "feats.json"),
    (Item, "items.json"),
    (Item, "magic_items.json"),
    (PersonalItem, "personal_items.json"),
    (Resource, "resources.json"),
    (DistrictType, "district_types.json"),
    (Guild, "guilds.json"),
    (Familiar, "familiars.json"),
    (PersonalityType, "personalities.json"),
    (Disease, "diseases.json"),
]


def standard_slugs():
    """{model: set of slugs in the data files}, racial traits included."""
    slugs = {}
    for model, filename in FILES:
        entries = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
        # Items come from two files (mundane and magic): their slugs add up.
        slugs.setdefault(model, set()).update(entry["slug"] for entry in entries)
        if model is Race:
            slugs[RacialTrait] = {trait["slug"] for entry in entries
                                  for trait in entry.get("traits", ())}
    return slugs


def extra_entries():
    """The entries that are not in the data files: {model: [entries]}."""
    slugs = standard_slugs()
    extras = {}
    for model in list(dict.fromkeys(model for model, _file in FILES)) + [RacialTrait]:
        rows = list(model.objects.exclude(slug__in=slugs[model]).order_by("name"))
        if rows:
            extras[model] = rows
    return extras


class ResetBlocked(Exception):
    """Hand-added entries are still used: {entry: [settlements]}."""

    def __init__(self, used):
        super().__init__("Some hand-added entries are still used by settlements.")
        self.used = used


@transaction.atomic
def reset_to_standard():
    """Run the reset. Returns {model: number of hand-added entries deleted}.

    Raises ResetBlocked (and changes nothing) while a settlement uses a
    hand-added entry.
    """
    extras = extra_entries()
    used = in_use([entry for rows in extras.values() for entry in rows])
    if used:
        raise ResetBlocked(used)
    deleted = {}
    for model, rows in extras.items():
        model.objects.filter(pk__in=[row.pk for row in rows]).delete()
        deleted[model] = len(rows)
    call_command("load_srd", reset=True, verbosity=0, stdout=io.StringIO())  # no report
    # Sources added by hand, now without content.
    Source.objects.exclude(abbreviation__in=SOURCES).delete()
    transaction.on_commit(lambda: rules_reset.send(reset_to_standard))
    return deleted


"""Load the rules content into the database: python manage.py load_srd

Safe to run repeatedly: existing entries are updated, never duplicated.
NOTE: this overwrites manual edits to loaded entries. To customize a race,
class, deity or business type, create a new entry instead of editing the
loaded one. Weight rules are created or updated, never deleted: rules added
by hand in the admin survive a reload.

The command name is historical: it also loads content that is not SRD
(the extended deity list and the business table from "Medieval Demographics
Made Easy"). Each entry names its own source.
"""
import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from rules.models import (
    BusinessType,
    BusinessWeightRule,
    CharacterClass,
    ClassWeightRule,
    Deity,
    DeityWeightRule,
    Domain,
    Race,
    Source,
)

# rules/data/srd/, found relative to this file (parents[2] = the "rules" folder).
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "srd"

# The sources this command creates: abbreviation -> (full name, is_srd).
SOURCES = {
    "SRD": ("System Reference Document 3.5", True),
    "EXT": ("Extended deity list (not SRD)", False),
    "MDME": ("Medieval Demographics Made Easy (S. John Ross)", False),
}

# For the weight rule files: (key in the file, target model, rule model,
# name of the rule model's link field).
RULE_TARGETS = [
    ("classes", CharacterClass, ClassWeightRule, "character_class"),
    ("deities", Deity, DeityWeightRule, "deity"),
    ("businesses", BusinessType, BusinessWeightRule, "business_type"),
]

# The fields that together identify one rule, with their "empty" values.
RULE_IDENTITY_FIELDS = ("requires_tag", "forbids_tag", "boost_tag", "parameter")
RULE_OTHER_FIELDS = ("strength", "note")

# PROVISIONAL base weights for deities (my assumptions): by rank, reduced for
# faiths practiced in hiding. A deity entry can override this by giving its
# own "base_weight" in deities.json.
DEITY_RANK_WEIGHT = {
    "greater": 100,
    "intermediate": 60,
    "lesser": 15,
    "demigod": 5,
    "demon_lord": 3,
}
HIDDEN_WORSHIP_FACTOR = 0.2


def default_deity_weight(entry):
    """Base weight of a deity entry that does not give one: rank and worship style."""
    weight = DEITY_RANK_WEIGHT[entry["rank"]]
    if entry.get("worship_style") == "hidden":
        weight *= HIDDEN_WORSHIP_FACTOR
    return max(1, round(weight))  # at least 1: a weight of 0 would mean "ruled out"


class Command(BaseCommand):
    help = "Load rules content (races, classes, domains, deities, businesses, weight rules)."

    # atomic: if anything fails halfway, nothing is saved. The database is
    # never left with half-loaded data.
    @transaction.atomic
    def handle(self, *args, **options):
        sources = {}
        for abbreviation, (name, is_srd) in SOURCES.items():
            sources[abbreviation], _ = Source.objects.get_or_create(
                abbreviation=abbreviation,
                defaults={"name": name, "is_srd": is_srd},
            )

        # Order matters: deities link to domains, and rules link to
        # classes, deities and business types, so the targets must exist first.
        self._load("races.json", Race, sources)
        self._load("classes.json", CharacterClass, sources)
        self._load("domains.json", Domain, sources)
        self._load("deities.json", Deity, sources)
        self._load_deity_affinities("deity_affinities.json")
        self._load("businesses.json", BusinessType, sources)
        self._load_rules("weight_rules.json")
        self._load_rules("business_rules.json")

    def _load(self, filename, model, sources):
        """Read one JSON file and create or update one row per entry."""
        entries = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
        for entry in entries:
            # "slug" identifies the entry; "source" and "domains" need special
            # handling; everything else is plain data to write.
            fields = {
                k: v for k, v in entry.items()
                if k not in ("slug", "source", "domains")
            }
            # Deities without an explicit base weight get one from rank and style.
            if model is Deity and "base_weight" not in fields:
                fields["base_weight"] = default_deity_weight(entry)

            # Entries without a "source" key (races, classes) default to SRD.
            source = sources[entry.get("source", "SRD")]
            obj, created = model.objects.update_or_create(
                slug=entry["slug"], defaults={**fields, "source": source}
            )

            # Many-to-many links can only be set once the row exists.
            if "domains" in entry:
                self._link_domains(obj, entry["domains"])

            verb = "Created" if created else "Updated"
            self.stdout.write(f"{verb} {model._meta.verbose_name}: {obj.name}")

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(entries)} {model._meta.verbose_name_plural}."))

    def _link_domains(self, deity, slugs):
        domains = Domain.objects.filter(slug__in=slugs)
        missing = set(slugs) - {d.slug for d in domains}
        if missing:
            # Fail loudly: a typo in the data file should never pass silently.
            raise CommandError(f"{deity.name}: unknown domain slug(s) {sorted(missing)}")
        deity.domains.set(domains)  # replaces the links, so reruns stay correct

    def _load_deity_affinities(self, filename):
        """Set the racial affinity of each deity listed in the file.

        Deities not listed keep whatever they have, so affinities entered by
        hand in the admin survive a reload, unless the file lists that deity.
        """
        data = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
        for slug, races in data.items():
            deity = Deity.objects.filter(slug=slug).first()
            if deity is None:
                raise CommandError(f"Affinity file names an unknown deity slug: {slug!r}")
            if not isinstance(races, list) or not all(isinstance(r, str) for r in races):
                raise CommandError(f"{slug}: affinity must be a list of race slugs.")
            deity.racial_affinity = races
            deity.save(update_fields=["racial_affinity", "updated_at"])

        self.stdout.write(self.style.SUCCESS(f"Loaded {len(data)} deity affinities."))

    def _load_rules(self, filename):
        """Create or update the weight rules listed in the file.

        A file only needs the keys it has rules for.
        """
        data = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))

        for key, model, rule_model, link in RULE_TARGETS:
            if key not in data:
                continue

            count = 0
            for slug, rules in data[key].items():
                target = model.objects.filter(slug=slug).first()
                if target is None:
                    raise CommandError(f"Rule file names an unknown {key} slug: {slug!r}")

                for rule in rules:
                    unknown = set(rule) - set(RULE_IDENTITY_FIELDS) - set(RULE_OTHER_FIELDS)
                    if unknown:
                        # e.g. "strenght": a typo must never be silently ignored.
                        raise CommandError(f"{slug}: unknown rule field(s) {sorted(unknown)}")

                    # The fields that identify the rule; unused ones stay empty.
                    identity = {name: rule.get(name, "") for name in RULE_IDENTITY_FIELDS}
                    other = {
                        "strength": rule.get("strength", 1.0),
                        "note": rule.get("note", ""),
                    }

                    # Validate before saving: exactly one condition, a known
                    # slider name, a positive strength.
                    candidate = rule_model(**{link: target}, **identity, **other)
                    try:
                        candidate.full_clean(validate_unique=False, validate_constraints=False)
                    except ValidationError as error:
                        raise CommandError(f"Invalid rule for {slug}: {error}")

                    rule_model.objects.update_or_create(
                        **{link: target}, **identity, defaults=other
                    )
                    count += 1

            self.stdout.write(self.style.SUCCESS(f"Loaded {count} {key} weight rules."))
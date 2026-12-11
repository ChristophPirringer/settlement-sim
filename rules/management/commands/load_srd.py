"""Load the rules content into the database: python manage.py load_srd

Safe to run repeatedly: existing entries are updated, never duplicated.
NOTE: this overwrites manual edits to loaded entries. To customize a race,
class, deity or business type, create a new entry instead of editing the
loaded one. Weight rules are created or updated, never deleted: rules added
by hand in the admin survive a reload.

Everything about one kind of entry lives in its own file: a race's traits
in races.json, the weight rules of a class, deity or business type under
"rules" in its entry. A trait shared by several races (low-light vision) is
written out in each of them; the copies must be identical.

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
    Profession,
    Race,
    RacialTrait,
    Source,
)

# rules/data/srd/, found relative to this file (parents[2] = the "rules" folder).
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "srd"

# The sources this command creates: abbreviation -> (full name, is_srd).
SOURCES = {
    "SRD": ("System Reference Document 3.5", True),
    "EXT": ("Extended deity list (not SRD)", False),
    "MDME": ("Medieval Demographics Made Easy (S. John Ross)", False),
    "HOUSE": ("Settlement Simulator additions (not SRD)", False),
}

# Kinds of entry that can have weight rules: the rule model and the name of
# its link field.
RULE_MODELS = {
    CharacterClass: (ClassWeightRule, "character_class"),
    Deity: (DeityWeightRule, "deity"),
    BusinessType: (BusinessWeightRule, "business_type"),
}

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
    help = "Load rules content (races, classes, domains, deities, professions, businesses, weight rules)."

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

        # Order matters: deities link to domains and business types to
        # professions, so those must exist first.
        self._traits_seen = {}  # trait slug -> its definition, for the copy check
        self._load("races.json", Race, sources)
        self._load("classes.json", CharacterClass, sources)
        self._load("domains.json", Domain, sources)
        self._load("deities.json", Deity, sources)
        self._load("professions.json", Profession, sources)
        self._load("businesses.json", BusinessType, sources)

    def _load(self, filename, model, sources):
        """Read one JSON file and create or update one row per entry."""
        entries = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
        rule_count = 0
        for entry in entries:
            # "slug" identifies the entry; "source", "domains" and "rules" need
            # special handling; everything else is plain data to write.
            fields = {
                k: v for k, v in entry.items()
                if k not in ("slug", "source", "domains", "rules", "traits", "professions")
            }
            # Deities without an explicit base weight get one from rank and style.
            if model is Deity and "base_weight" not in fields:
                fields["base_weight"] = default_deity_weight(entry)

            # Entries without a "source" key (races, classes) default to SRD.
            source = sources[entry.get("source", "SRD")]
            obj, created = model.objects.update_or_create(
                slug=entry["slug"], defaults={**fields, "source": source}
            )

            # Many-to-many links and rules can only be set once the row exists.
            if "domains" in entry:
                self._link_domains(obj, entry["domains"])
            if "traits" in entry:
                self._save_traits(obj, entry["traits"], sources)
            if "professions" in entry:
                self._link_professions(obj, entry["professions"])
            if "rules" in entry:
                rule_count += self._save_rules(obj, entry["rules"])

            verb = "Created" if created else "Updated"
            self.stdout.write(f"{verb} {model._meta.verbose_name}: {obj.name}")

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(entries)} {model._meta.verbose_name_plural}."))
        if rule_count:
            self.stdout.write(self.style.SUCCESS(
                f"Loaded {rule_count} weight rules for {model._meta.verbose_name_plural}."))

    def _link_domains(self, deity, slugs):
        domains = Domain.objects.filter(slug__in=slugs)
        missing = set(slugs) - {d.slug for d in domains}
        if missing:
            # Fail loudly: a typo in the data file should never pass silently.
            raise CommandError(f"{deity.name}: unknown domain slug(s) {sorted(missing)}")
        deity.domains.set(domains)  # replaces the links, so reruns stay correct

    def _save_traits(self, race, definitions, sources):
        """Create or update the race's traits (full definitions) and link them.

        A shared trait is written out in every race that has it: all copies
        must be identical, or loading stops.
        """
        traits = []
        for definition in definitions:
            if not isinstance(definition, dict) or "slug" not in definition:
                raise CommandError(f"{race.name}: every trait must be a dictionary with a slug.")
            slug = definition["slug"]
            earlier = self._traits_seen.setdefault(slug, definition)
            if earlier != definition:
                raise CommandError(
                    f"{race.name}: trait {slug!r} differs from its copy in another race. "
                    "Shared traits must be identical everywhere.")
            fields = {k: v for k, v in definition.items() if k not in ("slug", "source")}
            trait = RacialTrait(slug=slug, source=sources[definition.get("source", "SRD")], **fields)
            try:
                trait.full_clean(exclude=["slug"])
            except ValidationError as error:
                raise CommandError(f"{race.name}: invalid trait {slug!r}: {error}")
            trait, _ = RacialTrait.objects.update_or_create(
                slug=slug, defaults={**fields, "source": trait.source})
            traits.append(trait)
        race.traits.set(traits)  # replaces the links, so reruns stay correct

    def _link_professions(self, business_type, slugs):
        professions = Profession.objects.filter(slug__in=slugs)
        missing = set(slugs) - {p.slug for p in professions}
        if missing:
            # Fail loudly: a typo in the data file should never pass silently.
            raise CommandError(
                f"{business_type.name}: unknown profession slug(s) {sorted(missing)}")
        business_type.professions.set(professions)  # replaces the links
        # The first profession listed is the owner's.
        business_type.owner_profession = professions.get(slug=slugs[0]) if slugs else None
        business_type.save(update_fields=["owner_profession"])

    def _save_rules(self, target, rules):
        """Create or update the weight rules of one entry. Returns how many.

        Every rule is checked first: exactly one condition, a known slider
        name, a positive strength, no unknown fields.
        """
        if type(target) not in RULE_MODELS:
            raise CommandError(f"{target.slug}: this kind of entry cannot have weight rules.")
        rule_model, link = RULE_MODELS[type(target)]

        if not isinstance(rules, list):
            raise CommandError(f"{target.slug}: 'rules' must be a list.")

        for rule in rules:
            if not isinstance(rule, dict):
                raise CommandError(f"{target.slug}: every rule must be a dictionary.")
            unknown = set(rule) - set(RULE_IDENTITY_FIELDS) - set(RULE_OTHER_FIELDS)
            if unknown:
                # e.g. "strenght": a typo must never be silently ignored.
                raise CommandError(f"{target.slug}: unknown rule field(s) {sorted(unknown)}")

            # The fields that identify the rule; unused ones stay empty.
            identity = {name: rule.get(name, "") for name in RULE_IDENTITY_FIELDS}
            other = {
                "strength": rule.get("strength", 1.0),
                "note": rule.get("note", ""),
            }

            candidate = rule_model(**{link: target}, **identity, **other)
            try:
                candidate.full_clean(validate_unique=False, validate_constraints=False)
            except ValidationError as error:
                raise CommandError(f"Invalid rule for {target.slug}: {error}")

            rule_model.objects.update_or_create(**{link: target}, **identity, defaults=other)

        return len(rules)
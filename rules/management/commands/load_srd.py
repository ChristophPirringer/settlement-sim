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
    Feat,
    Item,
    PersonalItem,
    Disease,
    Familiar,
    Guild,
    PersonalityType,
    Resource,
    DistrictType,
    DistrictTypeWeightRule,
    RulesSettings,
    Profession,
    Race,
    RacialTrait,
    Role,
    Source,
    Spell,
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
    DistrictType: (DistrictTypeWeightRule, "district_type"),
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


def field_defaults(model):
    """The default value of every plain field of a model (no id, slug, source,
    timestamps, many-to-many links): what a reset writes before the file's values."""
    skip = {"id", "slug", "source", "created_at", "updated_at"}
    return {
        field.name: field.get_default()
        for field in model._meta.concrete_fields
        if field.name not in skip and not field.primary_key
    }


def default_deity_weight(entry):
    """Base weight of a deity entry that does not give one: rank and worship style."""
    weight = DEITY_RANK_WEIGHT[entry["rank"]]
    if entry.get("worship_style") == "hidden":
        weight *= HIDDEN_WORSHIP_FACTOR
    return max(1, round(weight))  # at least 1: a weight of 0 would mean "ruled out"


class Command(BaseCommand):
    help = "Load rules content (races, classes, domains, deities, professions, businesses, roles, weight rules)."

    # keep, only from code: {(table, slug)} of existing entries to leave as they
    # are (desktop/prepare.py: those the superadmin has changed).
    stealth_options = ("keep",)

    # atomic: if anything fails halfway, nothing is saved. The database is
    # never left with half-loaded data.
    def add_arguments(self, parser):
        parser.add_argument(
            "--reset", action="store_true",
            help="Put every field of the entries in the files back to the file's value "
                 "or the default, and drop weight rules the files do not have. "
                 "Entries that are not in the files are left alone (see rules/reset.py).")

    @transaction.atomic
    def handle(self, *args, **options):
        self.reset = options.get("reset", False)
        self.keep = options.get("keep") or set()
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
        self._load("spells.json", Spell, sources, quiet=True)
        self._load("feats.json", Feat, sources, quiet=True)
        self._load("items.json", Item, sources, quiet=True)
        self._load("magic_items.json", Item, sources, quiet=True)
        self._load("personal_items.json", PersonalItem, sources, quiet=True)
        self._load("roles.json", Role, sources, quiet=True)
        self._load("resources.json", Resource, sources, quiet=True)
        self._load("district_types.json", DistrictType, sources, quiet=True)
        self._load("guilds.json", Guild, sources, quiet=True)
        self._load("familiars.json", Familiar, sources, quiet=True)
        self._load("personalities.json", PersonalityType, sources, quiet=True)
        self._load("diseases.json", Disease, sources, quiet=True)
        if self.reset:
            RulesSettings.objects.update_or_create(pk=1, defaults=field_defaults(RulesSettings))
        else:
            RulesSettings.current()

    def _load(self, filename, model, sources, quiet=False):
        """Read one JSON file and create or update one row per entry.

        quiet: report only the total, not every entry (spells, feats).
        """
        entries = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
        rule_count = 0
        # Keys handled apart from the plain fields: links (only where the
        # model has them; a role's "professions" and "rules" are plain JSON).
        links = [key for key in ("domains", "traits", "professions") if _is_m2m(model, key)]
        has_rules = model in RULE_MODELS
        special = {"slug", "source", *(["race"] if model is BusinessType else []), *links, *(["rules"] if has_rules else [])}
        for entry in entries:
            # "slug" identifies the entry; "source", "domains" and "rules" need
            # special handling; everything else is plain data to write.
            fields = {k: v for k, v in entry.items() if k not in special}
            unknown = sorted(k for k in fields if not _is_field(model, k))
            if unknown:
                # e.g. "rules" on a race: fail loudly instead of ignoring it.
                raise CommandError(f"{filename}: {entry.get('slug')}: unknown key(s) {unknown}")
            # Deities without an explicit base weight get one from rank and style.
            if model is Deity and "base_weight" not in fields:
                fields["base_weight"] = default_deity_weight(entry)

            if (model._meta.db_table, entry["slug"]) in self.keep:
                continue
            # Entries without a "source" key (races, classes) default to SRD.
            source = sources[entry.get("source", "SRD")]
            if model is BusinessType:
                fields["race"] = Race.objects.get(slug=entry["race"]) if entry.get("race") else None
            if self.reset:
                # Fields the file does not mention go back to their default too.
                fields = {**field_defaults(model), **fields}
            obj, created = model.objects.update_or_create(
                slug=entry["slug"], defaults={**fields, "source": source}
            )
            if self.reset and type(obj) in RULE_MODELS:
                rule_model, link = RULE_MODELS[type(obj)]
                rule_model.objects.filter(**{link: obj}).delete()

            if self.reset:
                # Links the file does not give are cleared.
                for key in links:
                    if key not in entry:
                        getattr(obj, key).clear()
            # Many-to-many links and rules can only be set once the row exists.
            if "domains" in links and "domains" in entry:
                self._link_domains(obj, entry["domains"])
            if "traits" in links and "traits" in entry:
                self._save_traits(obj, entry["traits"], sources)
            if "professions" in links and "professions" in entry:
                self._link_professions(obj, entry["professions"])
            if has_rules and "rules" in entry:
                rule_count += self._save_rules(obj, entry["rules"])

            if not quiet:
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
            if self.reset:
                fields = {**field_defaults(RacialTrait), **fields}
            if (RacialTrait._meta.db_table, slug) in self.keep:
                trait = RacialTrait.objects.get(slug=slug)
            else:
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


def _is_m2m(model, name):
    try:
        return model._meta.get_field(name).many_to_many
    except Exception:
        return False


def _is_field(model, name):
    try:
        model._meta.get_field(name)
        return True
    except Exception:
        return False

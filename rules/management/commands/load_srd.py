"""Load the rules content into the database: python manage.py load_srd

Safe to run repeatedly: existing entries are updated, never duplicated.
NOTE: this overwrites manual edits to loaded entries. To customize a race,
class or deity, create a new entry instead of editing the loaded one.

The command name is historical: it also loads the "EXT" content (the
extended deity list), which is not SRD. Each entry names its own source.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from rules.models import CharacterClass, Deity, Domain, Race, Source

# rules/data/srd/, found relative to this file (parents[2] = the "rules" folder).
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "srd"

# The sources this command creates: abbreviation -> (full name, is_srd).
SOURCES = {
    "SRD": ("System Reference Document 3.5", True),
    "EXT": ("Extended deity list (not SRD)", False),
}


class Command(BaseCommand):
    help = "Load rules content (races, classes, domains, deities) into the database."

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

        # Order matters: deities link to domains, so domains must exist first.
        self._load("races.json", Race, sources)
        self._load("classes.json", CharacterClass, sources)
        self._load("domains.json", Domain, sources)
        self._load("deities.json", Deity, sources)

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
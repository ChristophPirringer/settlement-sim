"""Load the SRD rules content into the database: python manage.py load_srd

Safe to run repeatedly: existing entries are updated, never duplicated.
NOTE: this overwrites manual edits to SRD entries. To customize a race or
class, create a new entry instead of editing the SRD one.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from rules.models import CharacterClass, Race, Source

# rules/data/srd/, found relative to this file (parents[2] = the "rules" folder).
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "srd"


class Command(BaseCommand):
    help = "Load SRD rules content (races and classes so far) into the database."

    # atomic: if anything fails halfway, nothing is saved. The database is
    # never left with half-loaded data.
    @transaction.atomic
    def handle(self, *args, **options):
        source, _ = Source.objects.get_or_create(
            abbreviation="SRD",
            defaults={"name": "System Reference Document 3.5", "is_srd": True},
        )

        self._load("races.json", Race, source)
        self._load("classes.json", CharacterClass, source)

    def _load(self, filename, model, source):
        """Read one JSON file and create or update one row per entry."""
        entries = json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
        for entry in entries:
            # The slug identifies the entry; everything else is data to write.
            fields = {k: v for k, v in entry.items() if k != "slug"}
            obj, created = model.objects.update_or_create(
                slug=entry["slug"], defaults={**fields, "source": source}
            )
            verb = "Created" if created else "Updated"
            self.stdout.write(f"{verb} {model._meta.verbose_name}: {obj.name}")

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(entries)} {model._meta.verbose_name_plural}."))
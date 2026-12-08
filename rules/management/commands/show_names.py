"""Show sample names of a race, to tune its naming profile.

Examples:
  python manage.py show_names elf
  python manage.py show_names dwarf --count 15 --seed 7
"""
from django.core.management.base import BaseCommand, CommandError

from engine.names import person_name
from rules.models import Race


class Command(BaseCommand):
    help = "Show sample female and male names of a race."

    def add_arguments(self, parser):
        parser.add_argument("race", help="The race's slug, e.g. elf or half-orc.")
        parser.add_argument("--count", type=int, default=10, help="Names per sex (default 10).")
        parser.add_argument("--seed", type=int, default=1, help="Seed (default 1).")

    def handle(self, *args, **options):
        slug, count, seed = options["race"], options["count"], options["seed"]
        if not Race.objects.filter(slug=slug).exists():
            raise CommandError(f"There is no race with the slug {slug!r}.")

        profiles = {race.slug: race.naming for race in Race.objects.all() if race.naming}
        for number, sex in enumerate(("female", "male")):
            names = []
            for index in range(count):
                # A different index range per sex, so both lines differ.
                given, family = person_name(seed, index + number * count, slug, sex, profiles)
                names.append(f"{given} {family}".strip())
            self.stdout.write(f"{sex:<7} " + ", ".join(names))
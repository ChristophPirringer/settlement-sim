"""Show how settlement inputs change class or deity weights.

Examples:
  python manage.py show_weights
  python manage.py show_weights --set militarization=100
  python manage.py show_weights --set religiosity=90 wealth=20 --tags forest
  python manage.py show_weights --deities --tags underground
"""
from django.core.management.base import BaseCommand, CommandError

from engine.parameters import full_tags, shift_parameters, with_defaults
from rules.weighting import class_weights, deity_weights


class Command(BaseCommand):
    help = "Show class or deity weights for a settlement described on the command line."

    def add_arguments(self, parser):
        parser.add_argument(
            "--set", nargs="*", default=[], metavar="NAME=VALUE",
            help="Slider values from 0 to 100, e.g. militarization=100. Others stay at 50.",
        )
        parser.add_argument(
            "--tags", default="", help="Comma-separated settlement tags, e.g. forest,water.",
        )
        parser.add_argument(
            "--deities", action="store_true", help="Show deities instead of classes.",
        )

    def handle(self, *args, **options):
        # Turn "militarization=100" into {"militarization": 100}.
        overrides = {}
        for item in options["set"]:
            name, separator, value = item.partition("=")
            if not separator:
                raise CommandError(f"Expected NAME=VALUE, got {item!r}.")
            try:
                overrides[name] = int(value)
            except ValueError:
                raise CommandError(f"{name}: {value!r} is not a whole number.")

        try:
            parameters = with_defaults(overrides)
        except ValueError as error:
            raise CommandError(str(error))

        # As a settlement would: derived tags added, sliders moved by conditions.
        tags = full_tags(t.strip() for t in options["tags"].split(",") if t.strip())
        parameters = shift_parameters(parameters, tags)

        compute = deity_weights if options["deities"] else class_weights
        weights = compute(parameters, tags)
        total = sum(weights.values())

        # Heaviest first. "share" is each weight as a percentage of the total.
        for slug, weight in sorted(weights.items(), key=lambda pair: -pair[1]):
            share = weight / total * 100 if total else 0
            self.stdout.write(f"{slug:<14}{weight:>10.1f}{share:>8.2f}%")
import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from engine.demographics import community_size
from engine.parameters import MAX_POPULATION, MIN_POPULATION, TAGS, with_defaults

# The largest seed we accept: it must fit in a PositiveIntegerField on every database.
MAX_SEED = 2**31 - 1


def generate_seed():
    """A random seed in the range a PositiveIntegerField can store."""
    return secrets.randbelow(MAX_SEED + 1)


class Settlement(models.Model):
    """The inputs that define one settlement.

    Everything else about it (people, businesses, temples...) will be
    generated from these inputs plus the seed.
    """

    # CASCADE: deleting a user also deletes their settlements.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="settlements",
    )
    name = models.CharField(max_length=100)

    # Same inputs and same seed always give the same settlement.
    seed = models.PositiveIntegerField(default=generate_seed)

    population = models.PositiveIntegerField(
        validators=[MinValueValidator(MIN_POPULATION), MaxValueValidator(MAX_POPULATION)]
    )

    # Slider values, e.g. {"militarization": 80}. Sliders not listed count as 50.
    parameters = models.JSONField(default=dict, blank=True)

    # Yes/no facts, e.g. ["coastal", "water"]. Allowed values: engine.parameters.TAGS.
    tags = models.JSONField(default=list, blank=True)

    # The race(s) that dominate the settlement; several are allowed and they
    # share the dominant share equally. The form requires at least one. It is
    # optional here so that settlements created before this field existed
    # stay valid.
    dominant_races = models.ManyToManyField(
        "rules.Race", blank=True, related_name="dominated_settlements"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]  # most recently changed first

    def __str__(self):
        return self.name

    def clean(self):
        """Django calls this from full_clean() and in admin forms.

        JSON fields accept anything, so we check the contents ourselves.
        """
        try:
            with_defaults(self.parameters)
        except ValueError as error:
            raise ValidationError(f"Invalid parameters: {error}")

        unknown = set(self.tags) - set(TAGS)
        if unknown:
            raise ValidationError(f"Unknown tag(s): {sorted(unknown)}")

    @property
    def effective_parameters(self):
        """All slider values, with 50 filled in for any that are missing."""
        return with_defaults(self.parameters)

    @property
    def tag_set(self):
        """The tags as a set, the form the engine expects."""
        return set(self.tags)

    @property
    def size_class(self):
        """The DMG community size, e.g. "Large town"."""
        return community_size(self.population)
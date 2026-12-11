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

    # A fingerprint of the inputs the stored people were generated from.
    # If the inputs change, the people are outdated (see world/generation.py).
    people_fingerprint = models.CharField(max_length=64, blank=True)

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


class Sex(models.TextChoices):
    # The stored values must match engine/people.py.
    FEMALE = "female", "Female"
    MALE = "male", "Male"


class AgeGroup(models.TextChoices):
    # The stored values must match engine/people.py.
    ADULT = "adult", "Adult"
    MIDDLE = "middle", "Middle age"
    OLD = "old", "Old"
    VENERABLE = "venerable", "Venerable"


class MaritalStatus(models.TextChoices):
    # The stored values must match engine/marriage.py.
    SINGLE = "single", "Single"
    MARRIED = "married", "Married"
    WIDOWED = "widowed", "Widowed"


class Person(models.Model):
    """One adult inhabitant. More of the character sheet follows in later pieces."""

    settlement = models.ForeignKey(
        Settlement, on_delete=models.CASCADE, related_name="people")

    # Position in the settlement, starting at 0. It is also the number in
    # the person's random seed, so it must never change.
    index = models.PositiveIntegerField()

    # PROTECT: a race that still has inhabitants cannot be deleted.
    race = models.ForeignKey("rules.Race", on_delete=models.PROTECT, related_name="people")

    sex = models.CharField(max_length=6, choices=Sex.choices)
    age_group = models.CharField(max_length=10, choices=AgeGroup.choices)
    age = models.PositiveSmallIntegerField()

    # Names come from the race's naming profile (engine/names.py). The family
    # name is provisional: when households exist, a household's family name
    # will replace its members' individual ones.
    given_name = models.CharField(max_length=40, blank=True, default="")
    family_name = models.CharField(max_length=40, blank=True, default="")

    # Class and level (engine/classes.py). Empty for people generated before
    # classes existed: generate them again. PROTECT: a class that still has
    # people cannot be deleted.
    character_class = models.ForeignKey(
        "rules.CharacterClass", on_delete=models.PROTECT, null=True, blank=True,
        related_name="people",
    )
    level = models.PositiveSmallIntegerField(default=1)

    # Final ability scores (engine/abilities.py): method, class, race, age and
    # level included. 10 for people generated before abilities existed;
    # generate them again.
    str_score = models.PositiveSmallIntegerField(default=10)
    dex_score = models.PositiveSmallIntegerField(default=10)
    con_score = models.PositiveSmallIntegerField(default=10)
    int_score = models.PositiveSmallIntegerField(default=10)
    wis_score = models.PositiveSmallIntegerField(default=10)
    cha_score = models.PositiveSmallIntegerField(default=10)

    # Hit points (engine/combat.py): the first level is the maximum of the
    # hit die, every further level is rolled. 0 for people generated before
    # hit points existed; generate them again.
    hit_points = models.PositiveSmallIntegerField(default=0)

    # Marital status and spouse (engine/marriage.py). Couples are one man and
    # one woman for now, and the link goes both ways. A widowed person's late
    # spouse is not stored yet.
    marital_status = models.CharField(
        max_length=8, choices=MaritalStatus.choices, default=MaritalStatus.SINGLE)
    spouse = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["index"]
        constraints = [
            models.UniqueConstraint(
                fields=["settlement", "index"], name="unique_person_index"),
        ]

    @property
    def number(self):
        """The number shown to users: 1, 2, 3, ..."""
        return self.index + 1

    @property
    def full_name(self):
        """Given name and family name, e.g. "Elowen Thilion"."""
        return f"{self.given_name} {self.family_name}".strip()

    def __str__(self):
        return f"{self.settlement} #{self.number}"
    """One adult inhabitant. More of the character sheet follows in later pieces."""

    settlement = models.ForeignKey(
        Settlement, on_delete=models.CASCADE, related_name="people")

    # Position in the settlement, starting at 0. It is also the number in
    # the person's random seed, so it must never change.
    index = models.PositiveIntegerField()

    # PROTECT: a race that still has inhabitants cannot be deleted.
    race = models.ForeignKey("rules.Race", on_delete=models.PROTECT, related_name="people")

    sex = models.CharField(max_length=6, choices=Sex.choices)
    age_group = models.CharField(max_length=10, choices=AgeGroup.choices)
    age = models.PositiveSmallIntegerField()

    # Names come from the race's naming profile (engine/names.py). The family
    # name is provisional: when households exist, a household's family name
    # will replace its members' individual ones.
    given_name = models.CharField(max_length=40, blank=True, default="")
    family_name = models.CharField(max_length=40, blank=True, default="")

    # Class and level (engine/classes.py). Empty for people generated before
    # classes existed: generate them again. PROTECT: a class that still has
    # people cannot be deleted.
    character_class = models.ForeignKey(
        "rules.CharacterClass", on_delete=models.PROTECT, null=True, blank=True,
        related_name="people",
    )
    level = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["index"]
        constraints = [
            models.UniqueConstraint(
                fields=["settlement", "index"], name="unique_person_index"),
        ]

    @property
    def number(self):
        """The number shown to users: 1, 2, 3, ..."""
        return self.index + 1

    @property
    def full_name(self):
        """Given name and family name, e.g. "Elowen Thilion"."""
        return f"{self.given_name} {self.family_name}".strip()

    def __str__(self):
        return f"{self.settlement} #{self.number}"
    """One adult inhabitant. More of the character sheet follows in later pieces."""

    settlement = models.ForeignKey(
        Settlement, on_delete=models.CASCADE, related_name="people")

    # Position in the settlement, starting at 0. It is also the number in
    # the person's random seed, so it must never change.
    index = models.PositiveIntegerField()

    # PROTECT: a race that still has inhabitants cannot be deleted.
    race = models.ForeignKey("rules.Race", on_delete=models.PROTECT, related_name="people")

    sex = models.CharField(max_length=6, choices=Sex.choices)
    age_group = models.CharField(max_length=10, choices=AgeGroup.choices)
    age = models.PositiveSmallIntegerField()

    # Names come from the race's naming profile (engine/names.py). The family
    # name is provisional: when households exist, a household's family name
    # will replace its members' individual ones.
    given_name = models.CharField(max_length=40, blank=True, default="")
    family_name = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        ordering = ["index"]
        constraints = [
            models.UniqueConstraint(
                fields=["settlement", "index"], name="unique_person_index"),
        ]

    @property
    def number(self):
        """The number shown to users: 1, 2, 3, ..."""
        return self.index + 1

    @property
    def full_name(self):
        """Given name and family name, e.g. "Elowen Thilion"."""
        return f"{self.given_name} {self.family_name}".strip()

    def __str__(self):
        return f"{self.settlement} #{self.number}"
    """One adult inhabitant. More of the character sheet follows in later pieces."""

    settlement = models.ForeignKey(
        Settlement, on_delete=models.CASCADE, related_name="people")

    # Position in the settlement, starting at 0. It is also the number in
    # the person's random seed, so it must never change.
    index = models.PositiveIntegerField()

    # PROTECT: a race that still has inhabitants cannot be deleted.
    race = models.ForeignKey("rules.Race", on_delete=models.PROTECT, related_name="people")

    sex = models.CharField(max_length=6, choices=Sex.choices)
    age_group = models.CharField(max_length=10, choices=AgeGroup.choices)
    age = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["index"]
        constraints = [
            models.UniqueConstraint(
                fields=["settlement", "index"], name="unique_person_index"),
        ]

    @property
    def number(self):
        """The number shown to users: 1, 2, 3, ..."""
        return self.index + 1

    def __str__(self):
        return f"{self.settlement} #{self.number}"
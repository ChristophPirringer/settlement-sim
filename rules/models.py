from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import RegexValidator


class Source(models.Model):
    """Where a piece of rules content comes from, e.g. the SRD or a
    splatbook. Each settlement will later choose which sources are enabled."""

    name = models.CharField(max_length=100, unique=True)
    # Short label for tables and tags, e.g. "SRD", "PHB".
    abbreviation = models.CharField(max_length=20, unique=True)
    # SRD content is freely usable; other sources are admin-entered only.
    is_srd = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.abbreviation


class RulesEntity(models.Model):
    """Base class for everything defined by the rules (races, classes,
    feats, items, deities...).

    abstract = True means Django creates NO table for this class. Each
    model that inherits from it gets its own table containing these fields.
    """

    name = models.CharField(max_length=100)
    # The URL-friendly version of the name, e.g. "half-orc".
    # unique=True: no two entries can share an address.
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    # PROTECT: Django refuses to delete a Source that still has content.
    # Without it, deleting a Source would silently delete all its content.
    source = models.ForeignKey(Source, on_delete=models.PROTECT)

    # Lets admins hide an entry without deleting it.
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name


class Size(models.TextChoices):
    """The nine D&D 3.5 size categories. TextChoices gives us a fixed
    list of allowed values; the admin shows it as a dropdown."""

    FINE = "fine", _("Fine")
    DIMINUTIVE = "diminutive", _("Diminutive")
    TINY = "tiny", _("Tiny")
    SMALL = "small", _("Small")
    MEDIUM = "medium", _("Medium")
    LARGE = "large", _("Large")
    HUGE = "huge", _("Huge")
    GARGANTUAN = "gargantuan", _("Gargantuan")
    COLOSSAL = "colossal", _("Colossal")

# Dice are stored as text like "2d6" so admins can edit them in the admin.
# The engine will parse them when it rolls ages. The validator rejects
# anything that isn't <number>d<number>. It runs in forms and in full_clean(),
# not as a database rule.
dice_validator = RegexValidator(r"^\d+d\d+$", "Use dice notation such as 2d6.")

class Race(RulesEntity):
    """A playable or populating race: human, elf, half-orc, ..."""

    size = models.CharField(max_length=12, choices=Size.choices, default=Size.MEDIUM)
    # Base land speed in feet per round.
    base_speed = models.PositiveSmallIntegerField(default=30)

    # Racial ability adjustments, e.g. half-orc: +2 Str, -2 Int, -2 Cha.
    str_mod = models.SmallIntegerField(default=0)
    dex_mod = models.SmallIntegerField(default=0)
    con_mod = models.SmallIntegerField(default=0)
    int_mod = models.SmallIntegerField(default=0)
    wis_mod = models.SmallIntegerField(default=0)
    cha_mod = models.SmallIntegerField(default=0)

    # Level adjustment (LA): a race's strength as a character-level penalty.
    level_adjustment = models.SmallIntegerField(default=0)

        # --- Age brackets (PHB aging tables) ---
    # Starting age = adulthood_age + dice, where the dice depend on the
    # character's class group (simple / moderate / complex).
    adulthood_age = models.PositiveSmallIntegerField(default=15)
    start_age_dice_simple = models.CharField(
        max_length=10, default="1d4", validators=[dice_validator])
    start_age_dice_moderate = models.CharField(
        max_length=10, default="1d6", validators=[dice_validator])
    start_age_dice_complex = models.CharField(
        max_length=10, default="2d6", validators=[dice_validator])

    # Ages at which aging penalties begin.
    middle_age = models.PositiveSmallIntegerField(default=35)
    old_age = models.PositiveSmallIntegerField(default=53)
    venerable_age = models.PositiveSmallIntegerField(default=70)

    # Maximum age = venerable_age + this roll.
    max_age_dice = models.CharField(
        max_length=10, default="2d20", validators=[dice_validator])
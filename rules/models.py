from django.db import models
from django.utils.translation import gettext_lazy as _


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
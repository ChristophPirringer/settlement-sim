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

class ClassType(models.TextChoices):
    NPC = "npc", _("NPC class")
    PC = "pc", _("PC class")
    PRESTIGE = "prestige", _("Prestige class")


class HitDie(models.IntegerChoices):
    """The die size, stored as a number (4 means d4)."""

    D4 = 4, "d4"
    D6 = 6, "d6"
    D8 = 8, "d8"
    D10 = 10, "d10"
    D12 = 12, "d12"


class BabProgression(models.TextChoices):
    # The stored values must match engine/progression.py.
    FULL = "full", _("Good (+1 per level)")
    MEDIUM = "medium", _("Medium (3/4 per level)")
    POOR = "poor", _("Poor (1/2 per level)")


class SaveProgression(models.TextChoices):
    GOOD = "good", _("Good")
    POOR = "poor", _("Poor")


class CharacterClass(RulesEntity):
    """A class such as Commoner, Fighter or (later) a prestige class."""

    class_type = models.CharField(max_length=10, choices=ClassType.choices)
    hit_die = models.PositiveSmallIntegerField(choices=HitDie.choices)
    # Skill points gained per level, before the Intelligence modifier.
    skill_points_per_level = models.PositiveSmallIntegerField(default=2)

    bab_progression = models.CharField(max_length=10, choices=BabProgression.choices)
    fort_progression = models.CharField(max_length=10, choices=SaveProgression.choices)
    ref_progression = models.CharField(max_length=10, choices=SaveProgression.choices)
    will_progression = models.CharField(max_length=10, choices=SaveProgression.choices)

    # How common this class is relative to other classes in an average
    # settlement. Only the ratios matter: 1000 vs 10 means 100 times as common.
    # Settlement parameters adjust this later through weight rules.
    base_weight = models.PositiveIntegerField(default=10)

    class Meta:
        ordering = ["class_type", "name"]
        verbose_name_plural = "character classes"  # how the admin spells the plural

class Alignment(models.TextChoices):
    """The nine D&D alignments. Used by deities now and by characters."""

    LAWFUL_GOOD = "LG", _("Lawful Good")
    NEUTRAL_GOOD = "NG", _("Neutral Good")
    CHAOTIC_GOOD = "CG", _("Chaotic Good")
    LAWFUL_NEUTRAL = "LN", _("Lawful Neutral")
    TRUE_NEUTRAL = "N", _("True Neutral")
    CHAOTIC_NEUTRAL = "CN", _("Chaotic Neutral")
    LAWFUL_EVIL = "LE", _("Lawful Evil")
    NEUTRAL_EVIL = "NE", _("Neutral Evil")
    CHAOTIC_EVIL = "CE", _("Chaotic Evil")


class DeityRank(models.TextChoices):
    GREATER = "greater", _("Greater deity")
    INTERMEDIATE = "intermediate", _("Intermediate deity")
    LESSER = "lesser", _("Lesser deity")
    DEMIGOD = "demigod", _("Demigod")
    DEMON_LORD = "demon_lord", _("Demon lord")


class WorshipStyle(models.TextChoices):
    """How openly a faith is practiced. Later this decides whether a
    settlement can have a public temple of this deity."""

    OPEN = "open", _("Open temples")
    HIDDEN = "hidden", _("Hidden or cult worship")
    UNDERGROUND = "underground", _("Underground only")


class Domain(RulesEntity):
    """A cleric domain such as War or Trickery, granted by deities."""

    # The special power a cleric gets from the domain. Filled in later,
    # in text form first (like racial traits).
    granted_power = models.TextField(blank=True)


class Deity(RulesEntity):
    """A god, demigod or demon lord that people in a settlement can worship."""

    rank = models.CharField(max_length=12, choices=DeityRank.choices)
    alignment = models.CharField(max_length=2, choices=Alignment.choices)
    portfolio = models.CharField(max_length=200, blank=True)
    favored_weapon = models.CharField(max_length=100, blank=True)
    symbol = models.CharField(max_length=200, blank=True)
    typical_worshipers = models.CharField(max_length=300, blank=True)
    worship_style = models.CharField(
        max_length=12, choices=WorshipStyle.choices, default=WorshipStyle.OPEN
    )

    # Many-to-many: a deity has several domains, and a domain belongs to
    # several deities. related_name lets us ask a domain for its deities:
    # domain.deities.all()
    domains = models.ManyToManyField(Domain, blank=True, related_name="deities")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "deities"  # Django would otherwise say "deitys"
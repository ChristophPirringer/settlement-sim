from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from engine.abilities import validate_priority
from engine.wealth import format_cp
from engine.classes import parse_dice, validate_class_affinity
from engine.demographics import COMMUNITY_SIZE_NAMES
from engine.effects import validate_effects
from engine.spell_rolls import validate_rolls
from engine.names import validate_profile
from engine.prestige import validate_requirements
from engine.employment import CATEGORIES, validate_class_weights, validate_guards
from engine.parameters import PARAMETERS, TAGS
from engine.roles import validate_role_data
from engine.race_buildings import validate_stages
from engine.stock import validate_stock
from engine.business_names import validate_naming
from engine.districts import PLACEMENTS, TRADE_GROUPS, validate_district_type
from engine.schedules import CUSTOMERS, HOURS, WORK_HOURS
from engine.skills import validate_class_skills, validate_profession_data
from engine.weights import Rule

from .map_symbols import symbol_choices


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

    # Languages every member speaks, and those an Intelligence bonus can add.
    languages = models.JSONField(
        default=list, blank=True,
        help_text="Automatic languages, e.g. [\"Common\", \"Dwarven\"].")
    bonus_languages = models.JSONField(
        default=list, blank=True,
        help_text="Languages to choose from with an Intelligence bonus.")

    # How common this race is as a MINORITY in a settlement dominated by
    # another race. Only the ratios matter. Dominant races ignore this.
    base_weight = models.PositiveIntegerField(
        default=10,
        help_text="How common this race is as a minority elsewhere. Only ratios matter.",
    )

    # The special traits of this race (darkvision, save bonuses, ...). A shared
    # trait (low-light vision) belongs to several races.
    traits = models.ManyToManyField(
        "RacialTrait", blank=True, related_name="races",
        help_text="Special traits of this race. Their effects feed the character sheet.",
    )

    # How names of this race sound: a phonetic profile, see engine/names.py.
    # Empty means "use the default profile".
    naming = models.JSONField(
        default=dict,
        blank=True,
        help_text="Naming profile (JSON), see engine/names.py. Empty = default profile.",
    )

    # How much more or less likely each class is for this race: class slug ->
    # multiplier, e.g. {"fighter": 2.0} for dwarves. Empty = no preference.
    class_affinity = models.JSONField(
        default=dict,
        blank=True,
        help_text="Class slug -> multiplier, e.g. {\"fighter\": 2.0}. Empty = none.",
    )

    # The colours of the race's looks (engine/looks.py, PALETTE_KEYS): lists of
    # [colour, word] for skin, hair, red hair, light and dark eyes and the
    # special (elven or rare) eyes and hair. Empty = the built-in colours.
    palette = models.JSONField(
        default=dict,
        blank=True,
        help_text="The colours of skin, hair and eyes in portraits. Empty = the built-in colours.",
    )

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

    # How common this race is as a MINORITY in a settlement dominated by
    # another race. Only the ratios matter. Dominant races ignore this.
    base_weight = models.PositiveIntegerField(
        default=10,
        help_text="How common this race is as a minority elsewhere. Only ratios matter.",
    )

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

    # --- Families (engine/families.py) ---
    # Whose family name the children take and the spouse who marries in takes
    # too: the father's or the mother's. In a mixed couple whose races
    # disagree, the spouse with the higher Charisma decides.
    family_name_line = models.CharField(
        max_length=6, choices=[("father", "Father's line"), ("mother", "Mother's line")],
        default="father")
    # How many children the women of this race have, compared with humans (1).
    fertility = models.FloatField(
        default=1.0, validators=[MinValueValidator(0)],
        help_text="Family size of this race's women compared with humans (1.0).")
    # The alignment members of this race usually have (blank: none). A
    # tendency only: it makes that alignment and its neighbours more likely.
    alignment_tendency = models.CharField(
        max_length=2, choices=Alignment.choices, blank=True,
        help_text="Usual alignment of this race; blank for none.")

    def clean(self):
        """Django calls this from full_clean() and in admin forms."""
        if self.naming:
            try:
                validate_profile(self.naming)
            except ValueError as error:
                raise ValidationError({"naming": str(error)})
        try:
            validate_class_affinity(self.class_affinity)
        except ValueError as error:
            raise ValidationError({"class_affinity": str(error)})
        if self.palette:
            from engine.looks import clean_palette

            errors = clean_palette(self.palette, self.slug)[1]
            if errors:
                raise ValidationError({"palette": " ".join(errors)})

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

    # How much rarer each level is than the one below: 0.5 means half as many
    # at level 2 as at level 1. Commoners stay low (0.1), PC classes halve.
    level_ratio = models.FloatField(
        default=0.5,
        validators=[MinValueValidator(0.05), MaxValueValidator(0.9)],
        help_text="Each level is this much as common as the one below (0.05 to 0.9).",
    )

    # DMG "highest-level locals": the dice for the level of the highest-level
    # member of this class in a settlement, before the community modifier.
    highest_level_dice = models.CharField(
        max_length=5, default="1d4",
        help_text='Dice for the highest level in a settlement, e.g. "1d8" (DMG). '
                  "The community size modifier is added (thorp -3 ... metropolis +12).")

    # D&D 3.5 class skills. "Craft", "Profession", "Perform" and "Knowledge"
    # without a subject mean every subject; "Knowledge (arcana)" only that one.
    # The share of the DMG NPC gear value by level that people of this class
    # own (engine/wealth.py): 1 for the adventuring classes, less for the NPC
    # classes (a commoner 0.1).
    wealth_factor = models.FloatField(
        default=1.0, validators=[MinValueValidator(0)],
        help_text="Share of the DMG NPC gear value by level (engine/wealth.py).")
    # What people of this class own and how they choose it (engine/equipment.py):
    # weapon and armor proficiency, shields, preferred weapons, class kit,
    # how likely they are armed, armored, mounted, and the share of their
    # wealth spent on gear.
    equipment = models.JSONField(default=dict, blank=True)
    class_skills = models.JSONField(
        default=list, blank=True,
        help_text='Class skills, e.g. ["Climb", "Craft", "Knowledge (religion)"]. '
                  'A subject skill without a subject ("Craft") covers every subject.')
    # Classes that pick their class skills (the expert: any ten) pick this many,
    # in addition to class_skills.
    free_class_skills = models.PositiveSmallIntegerField(
        default=0, help_text="How many class skills of its own choice the class picks (expert: 10).")

    # --- From the SRD class description (rules/data/srd/classes.json) ---
    alignment = models.TextField(blank=True)  # the SRD text, e.g. "Any nonlawful."
    # The alignments a member may have, as codes ("LG", "N", ...); empty: any.
    allowed_alignments = models.JSONField(default=list, blank=True)
    # One entry per level: {"level": 1, "special": ["Bonus feat"],
    # "spells_per_day": [3, 1, null, ...], "spell_levels": [0, 1, ...],
    # "spells_known": [...]}. null means the class cannot cast that level yet.
    progression = models.JSONField(default=list, blank=True)
    # The class features as the SRD describes them: [{"name", "slug", "text"}].
    features = models.JSONField(default=list, blank=True)
    # Further SRD sections (ex-members, animal companions, ...): [{"title", "text"}].
    sections = models.JSONField(default=list, blank=True)
    # How the class casts spells (engine/spellcasting.py), empty for none:
    # {"kind": "arcane", "style": "spontaneous", "ability": "cha", "list": "bard"}.
    spellcasting = models.JSONField(default=dict, blank=True)
    # Which base classes people of this class take up as a second class, and
    # how readily (engine/class_paths.py): {"rogue": 2, "wizard": 1.5}. Only
    # the ratios matter.
    next_classes = models.JSONField(default=dict, blank=True)
    # A prestige class's requirements (engine/prestige.py), all of which a
    # character must meet before the first level: [{"base_attack": 6},
    # {"skill": "Hide", "ranks": 8}, {"feat": "dodge"}, ...]. Its progression
    # rows may say "casting": ["arcane"] (the level adds a spellcasting level
    # to an arcane class taken before) or "caster_level": ["divine"].
    requirements = models.JSONField(default=list, blank=True)
    # Feats the class grants or lets choose (engine/feats.py):
    # {"granted": {"1": ["track"]}, "bonus": [{"levels": [1, 2], "from": "fighter"}]}.
    feat_grants = models.JSONField(default=dict, blank=True)

    # The abilities this class needs most, most important first: all six
    # abilities exactly once. Empty = the default order (str, dex, con, int, wis, cha).
    ability_priority = models.JSONField(
        default=list,
        blank=True,
        help_text='All six abilities, most important first, e.g. ["str", "con", "dex", "wis", "cha", "int"]. Empty = default order.',
    )

    class Meta:
        ordering = ["class_type", "name"]
        verbose_name_plural = "character classes"  # how the admin spells the plural

    def clean(self):
        """JSON fields accept anything, so check the shape here."""
        if self.ability_priority:
            try:
                validate_priority(self.ability_priority)
            except ValueError as error:
                raise ValidationError({"ability_priority": str(error)})
        try:
            parse_dice(self.highest_level_dice)
        except ValueError as error:
            raise ValidationError({"highest_level_dice": str(error)})
        try:
            validate_class_skills(self.class_skills)
        except ValueError as error:
            raise ValidationError({"class_skills": str(error)})
        if not isinstance(self.next_classes, dict) or not all(
                isinstance(slug, str) and isinstance(weight, (int, float)) and weight >= 0
                for slug, weight in self.next_classes.items()):
            raise ValidationError({"next_classes": "A dictionary of class slug -> weight (0 or more)."})
        try:
            validate_requirements(self.requirements)
        except ValueError as error:
            raise ValidationError({"requirements": str(error)})
        codes = set(Alignment.values)
        if not isinstance(self.allowed_alignments, list) or not all(
                code in codes for code in self.allowed_alignments):
            raise ValidationError({"allowed_alignments": "A list of alignment codes such as \"LG\"."})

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
    # What the domain adds to spells (engine/effects.py, spell targets), e.g.
    # Good: [{"target": "caster_level", "bonus": 1, "type": "untyped",
    # "spells": {"descriptor": "Good"}}].
    effects = models.JSONField(
        default=list, blank=True,
        help_text=_('Effects on spells, e.g. [{"target": "caster_level", "bonus": 1, "type": "untyped", '
                    '"spells": {"descriptor": "Good"}}].'))

    def clean(self):
        try:
            validate_effects(self.effects)
        except ValueError as error:
            raise ValidationError({"effects": str(error)})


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

    # How common this deity is, before weight rules and race affinity.
    # Only the ratios between deities matter.
    base_weight = models.PositiveIntegerField(
        default=100,
        help_text="How common this deity is. Only ratios between deities matter.",
    )

    # Slugs of the races this deity is tied to, e.g. ["dwarf"] for Moradin.
    # Empty means a universal deity. The slugs may name races that are not in
    # the database yet (orc, kobold, dragon).
    racial_affinity = models.JSONField(
        default=list,
        blank=True,
        help_text="Race slugs this deity is tied to. Empty = universal.",
    )

    # Many-to-many: a deity has several domains, and a domain belongs to
    # several deities. related_name lets us ask a domain for its deities:
    # domain.deities.all()
    domains = models.ManyToManyField(Domain, blank=True, related_name="deities")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "deities"  # Django would otherwise say "deitys"

    def clean(self):
        """JSON fields accept anything, so check the shape here."""
        if not isinstance(self.racial_affinity, list) or not all(
            isinstance(slug, str) for slug in self.racial_affinity
        ):
            raise ValidationError("Racial affinity must be a list of race slugs.")

class WeightRule(models.Model):
    """Base class for rules that change how likely something is to appear
    in a settlement. abstract = True: no table of its own; each subclass
    below gets one table containing these fields.

    Exactly one of requires_tag, forbids_tag, boost_tag and parameter
    must be filled in (see clean()). The meaning of each is documented
    in engine/weights.py.
    """

    requires_tag = models.SlugField(
        blank=True, help_text="Settlement must have this tag, or the weight is 0.")
    forbids_tag = models.SlugField(
        blank=True, help_text="Settlement must NOT have this tag, or the weight is 0.")
    boost_tag = models.SlugField(
        blank=True, help_text="Weight is multiplied by Strength if the settlement has this tag. Strength above 1 boosts, below 1 reduces (0.3 = 30 percent as likely).")
    parameter = models.CharField(
        max_length=30, blank=True, choices=list(PARAMETERS.items()),
        help_text="Weight scales with this slider (50 = no effect, 100 = x Strength).")
    strength = models.FloatField(
        default=1.0, validators=[MinValueValidator(0.01)],
        help_text="Multiplier for 'boost tag' and 'parameter' rules. 1 = no effect. To rule something out completely use 'forbids tag' instead.")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        abstract = True

    def clean(self):
        """Django calls this during full_clean() and in admin forms."""
        conditions = (self.requires_tag, self.forbids_tag, self.boost_tag, self.parameter)
        if sum(bool(c) for c in conditions) != 1:
            raise ValidationError(
                "Fill in exactly one of: requires tag, forbids tag, boost tag, parameter."
            )

    def to_engine_rule(self):
        """Convert this database row into the plain object the engine uses."""
        return Rule(
            requires_tag=self.requires_tag,
            forbids_tag=self.forbids_tag,
            boost_tag=self.boost_tag,
            parameter=self.parameter,
            strength=self.strength,
        )

    def __str__(self):
        if self.requires_tag:
            return f"requires tag '{self.requires_tag}'"
        if self.forbids_tag:
            return f"forbidden by tag '{self.forbids_tag}'"
        if self.boost_tag:
            effect = "reduced" if self.strength < 1 else "boosted"
            return f"x{self.strength:g} if tag '{self.boost_tag}' ({effect})"
        direction = " (inverse)" if self.strength < 1 else ""
        return f"scaled by {self.parameter}, strength {self.strength:g}{direction}"


class ClassWeightRule(WeightRule):
    """A weight rule attached to one character class."""

    # CASCADE: deleting a class deletes its rules, since a rule means nothing
    # without its class. (Compare Source, where we used PROTECT instead.)
    character_class = models.ForeignKey(
        CharacterClass, on_delete=models.CASCADE, related_name="weight_rules")

    class Meta:
        # A class cannot have the same rule twice. The seed loader relies on this.
        constraints = [
            models.UniqueConstraint(
                fields=["character_class", "requires_tag", "forbids_tag", "boost_tag", "parameter"],
                name="unique_class_weight_rule",
            )
        ]


class DeityWeightRule(WeightRule):
    """A weight rule attached to one deity."""

    deity = models.ForeignKey(Deity, on_delete=models.CASCADE, related_name="weight_rules")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["deity", "requires_tag", "forbids_tag", "boost_tag", "parameter"],
                name="unique_deity_weight_rule",
            )
        ]

class OpeningHours(models.TextChoices):
    """When a business type is open (engine/schedules.py OPENING)."""

    DAY = "day", _("Workshop hours (7 to 18)")
    SHOP = "shop", _("Shop hours (8 to 18)")
    EARLY = "early", _("Early: before dawn to noon (4 to 12)")
    OFFICE = "office", _("Office hours (8 to 16)")
    EVENING = "evening", _("Midday to midnight (11 to 24)")
    NIGHT = "night", _("By night (19 to 4)")
    ALWAYS = "always", _("Always open, in shifts")
    TEMPLE = "temple", _("Holy site (5 to 21)")
    FIELDS = "fields", _("Dawn to dusk, outdoors (5 to 19)")


assert tuple(OpeningHours.values) == HOURS, "OpeningHours and engine.schedules.HOURS disagree"


class WorkHours(models.TextChoices):
    """When someone of a profession works (engine/schedules.py WORK_HOURS);
    empty: as their workplace is open."""

    DAY = "day", _("Workshop hours (7 to 18)")
    SHOP = "shop", _("Shop hours (8 to 18)")
    EARLY = "early", _("Early: before dawn to noon")
    OFFICE = "office", _("Office hours (8 to 16)")
    EVENING = "evening", _("Afternoon and evening")
    NIGHT = "night", _("By night (18 to 4)")
    ALWAYS = "always", _("In shifts round the clock")
    TEMPLE = "temple", _("Services morning and evening")
    FIELDS = "fields", _("Dawn to dusk, outdoors")
    SHIFTS = "shifts", _("A fixed shift of three")
    STREET = "street", _("Out in the streets by day")
    PATROL = "patrol", _("In shifts, half of it on patrol")
    TRAVEL = "travel", _("On the road some days")
    HOME = "home", _("Works at home")
    IDLE = "idle", _("No fixed work")


assert tuple(WorkHours.values) == WORK_HOURS, "WorkHours and engine.schedules.WORK_HOURS disagree"


class Customers(models.TextChoices):
    """Who comes to a business type in the course of a day
    (engine/schedules.py CUSTOMERS)."""

    DAILY = "daily", _("Daily needs: bread, meat, candles")
    DRINK = "drink", _("Food and drink")
    GOODS = "goods", _("Goods bought now and then")
    SERVICES = "services", _("Services: barber, bath, laundry, money")
    CARE = "care", _("The sick")
    ENTERTAINMENT = "entertainment", _("An evening's entertainment")
    NIGHT = "night", _("Night life: gambling and vice")
    LEARNING = "learning", _("Study and advice")
    OFFICIAL = "official", _("Official business")


assert tuple(Customers.values) == CUSTOMERS, "Customers and engine.schedules.CUSTOMERS disagree"


class Profession(RulesEntity):
    """A job a person can do: miller, blacksmith, watchman, ...

    Business types list the professions they employ. Some professions
    (farmer, labourer) belong to no business type yet. Later, people get a
    profession and the matching skills.
    """

    # Which classes can do this job (engine/employment.py): the category's
    # class weights, or this profession's own weights in class_weights.
    category = models.CharField(
        max_length=12, choices=[(c, c) for c in CATEGORIES], default="craft",
        help_text="Decides which classes can do this job (see engine/employment.py).")
    class_weights = models.JSONField(
        default=dict, blank=True,
        help_text='Optional: replaces the category\'s class weights, e.g. {"expert": 5, "adept": 1}. '
                  "A class not listed can never do this job.")

    # The key abilities, most important first: ["str", "wis"].
    abilities = models.JSONField(
        default=list, blank=True,
        help_text='Key abilities, most important first, e.g. ["str", "wis"].')
    # D&D 3.5 skills, e.g. ["Profession (miller)", "Appraise", "Craft (carpentry)"].
    # Optional: the item slugs this job's tools are; empty means the generator
    # picks them from the job's skills (engine/equipment.py).
    tools = models.JSONField(default=list, blank=True)
    skills = models.JSONField(
        default=list, blank=True,
        help_text='D&D 3.5 skills, e.g. ["Profession (miller)", "Appraise"].')
    # When they work (engine/schedules.py): empty for as their workplace is
    # open, or without one as their category works.
    work_hours = models.CharField(
        max_length=10, blank=True, choices=WorkHours.choices,
        help_text=_("When people of this profession work. Empty: as their workplace is open; without a "
                    "workplace, as is usual for the category (farming in the fields, labour in the streets ...)."))

    class Meta:
        ordering = ["name"]

    def clean(self):
        """JSON fields accept anything, so check the shape here."""
        try:
            validate_profession_data(self.abilities, self.skills)
            if self.class_weights:
                validate_class_weights(self.class_weights)
        except ValueError as error:
            raise ValidationError(str(error))


class RoleCategory(models.TextChoices):
    """The sections of the roles page, in this order."""
    GOVERNMENT = "government", _("Government")
    LAW = "law", _("Law and security")
    MILITARY = "military", _("Military")
    DIPLOMACY = "diplomacy", _("Diplomacy")
    RELIGION = "religion", _("Religion")
    HEALTH = "health", _("Health and welfare")
    TRADE = "trade", _("Trade and finance")
    PRODUCTION = "production", _("Farming and crafts")
    EDUCATION = "education", _("Education and knowledge")
    MAGIC = "magic", _("Magic")
    NATURE = "nature", _("Nature")
    SERVICES = "services", _("Public works and services")
    CULTURE = "culture", _("Culture")
    UNDERWORLD = "underworld", _("Underworld")
    INFORMAL = "informal", _("Informal power")


class Role(RulesEntity):
    """A position of note in a settlement: mayor, council member, parish
    priest, captain of the watch... Not a class or a profession: held by an
    inhabitant (engine/roles.py), or vacant."""

    category = models.CharField(max_length=12, choices=RoleCategory.choices, default=RoleCategory.GOVERNMENT)
    # Seats per community size: {"village": [1, 1], "small-town": [5, 9]}.
    seats = models.JSONField(default=dict, help_text='Seats per size, e.g. {"village": [1, 3]}.')
    npc_classes = models.JSONField(default=list, blank=True, help_text="Likely NPC classes (slugs).")
    pc_classes = models.JSONField(default=list, blank=True, help_text="Likely player classes (slugs).")
    professions = models.JSONField(default=list, blank=True, help_text="Professions that fit best (slugs).")
    profession_categories = models.JSONField(
        default=list, blank=True, help_text='Profession categories that fit, e.g. ["craft"].')
    businesses = models.JSONField(
        default=list, blank=True, help_text="Business types whose owner or staff fit (slugs).")
    requires_business = models.BooleanField(
        default=False, help_text="Only in settlements with one of these businesses, at most one seat each.")
    qualities = models.JSONField(default=list, blank=True, help_text='Any of "elder", "wealthy", "devout".')
    # The role that takes over in larger settlements (Headman -> Mayor): this
    # role carries over to larger sizes until the successor is listed.
    successor = models.SlugField(
        max_length=100, blank=True,
        help_text="Slug of the role that replaces this one in larger settlements, e.g. mayor for the headman.")
    importance = models.PositiveSmallIntegerField(
        choices=[(1, _("Leading figure")), (2, _("Notable")), (3, _("Other"))], default=3,
        help_text="Leading figures are shown at the top of a settlement.")
    rules = models.JSONField(
        default=list, blank=True,
        help_text='Weight rules, e.g. [{"parameter": "magic", "strength": 3}, {"boost_tag": "forest", '
                  '"strength": 2}].')

    class Meta:
        ordering = ["name"]

    def clean(self):
        try:
            validate_role_data(self.seats, self.qualities or [], self.rules or [], PARAMETERS, TAGS)
        except ValueError as error:
            raise ValidationError(str(error))


def default_staff():
    return [1, 3]


class TradeGroup(models.TextChoices):
    """What a business type is about, for the districts that draw it
    (engine/districts.py, DistrictType.trades). The values are
    engine.districts.TRADE_GROUPS."""

    FOOD = "food", _("Food")
    LODGING = "lodging", _("Drink and lodging")
    CLOTH = "cloth", _("Cloth and leather")
    METAL = "metal", _("Metalwork")
    BUILDING = "building", _("Wood and building")
    LUXURY = "luxury", _("Luxury goods")
    LEARNED = "learned", _("Learning")
    MAGIC = "magic", _("Magic")
    TRADE = "trade", _("Money and trade")
    RELIGIOUS = "religious", _("Religion")
    CIVIC = "civic", _("Government")
    MILITARY = "military", _("Military")
    MARITIME = "maritime", _("Shipping and fishing")
    FARMING = "farming", _("Farming and raw goods")
    SERVICE = "service", _("Services")
    CRIME = "crime", _("Crime")
    ENTERTAINMENT = "entertainment", _("Entertainment")


assert tuple(TradeGroup.values) == TRADE_GROUPS, "TradeGroup and engine.districts.TRADE_GROUPS disagree"


class Placement(models.TextChoices):
    """How a business type spreads over the districts (engine/districts.py,
    PLACEMENTS)."""

    QUARTER = "quarter", _("In its trade's quarters")
    NEIGHBOURHOOD = "neighbourhood", _("In every neighbourhood")
    TRAVELLERS = "travellers", _("At the market and the gates")


assert tuple(Placement.values) == PLACEMENTS, "Placement and engine.districts.PLACEMENTS disagree"


class BusinessType(RulesEntity):
    """A kind of business: shoemaker, inn, blacksmith, ..."""

    # One business of this kind per this many inhabitants, before the
    # per-settlement variation and the weight rules.
    support_value = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        help_text="One business of this kind per this many inhabitants.",
    )

    # A settlement basic: from this community size up, every settlement has at
    # least one (unless a requires/forbids rule rules the kind out). Empty:
    # no guarantee.
    basic_from = models.CharField(
        max_length=20, blank=True, choices=[(n, n) for n in COMMUNITY_SIZE_NAMES],
        help_text="Every settlement of this size or larger has at least one.")

    # A holy site (shrine, temple, ...): counted per established faith, with
    # the faith's followers in place of the population, and dedicated to that
    # faith's deity. For a holy site basic_from means: every faith of a
    # settlement this size or larger has at least one.
    holy_site = models.BooleanField(
        default=False,
        help_text="Counted per faith (followers instead of population) and dedicated to its deity.")

    # The building of a people (engine/race_buildings.py): one in every
    # settlement where the race is dominant, none elsewhere. PROTECT: else
    # the building would turn into an ordinary business.
    race = models.ForeignKey(
        Race, null=True, blank=True, on_delete=models.PROTECT, related_name="buildings",
        verbose_name=_("building of a race"),
        help_text=_("Set: every settlement where this race is dominant has exactly one, staffed by its people, "
                    "and the inhabitants per business and the weight rules do not count. Empty: an ordinary business."))
    stages = models.JSONField(
        default=list, blank=True,
        help_text=_("What a race's building grows into with the settlement; empty [] for ordinary businesses."))
    park = models.BooleanField(
        default=False, verbose_name=_("in a park"),
        help_text=_("A race's building that stands among trees on the town map, not on a yard."))

    # How many people work at one business of this kind, owner included:
    # [fewest, most].
    staff = models.JSONField(
        default=default_staff,
        help_text="Fewest and most people working at one business, owner included, e.g. [2, 4].")

    # The professions this kind of business employs. The owner has
    # owner_profession (the first profession listed in businesses.json).
    professions = models.ManyToManyField(
        Profession,
        blank=True,
        related_name="business_types",
        help_text="The professions this kind of business employs.",
    )
    owner_profession = models.ForeignKey(
        Profession, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="The owner's profession, e.g. Miller for mills.")
    # What the business may have for sale (engine/stock.py): fixed entries
    # and draws from the SRD items. Each business carries its own selection.
    stock = models.JSONField(
        default=list, blank=True,
        help_text="Fixed entries {name, tier, kind, price_cp, unit, ...} and SRD draws {items or pool, count}.")
    # Guards on top of the staff, for businesses that deal in valuables
    # (engine/employment.guard_count): {"count": [fewest, most], "profession"}.
    guards = models.JSONField(
        default=dict, blank=True,
        help_text="{count: [fewest, most], profession: guard}; empty for no guards.")
    # How its businesses are named (engine/business_names.py). Empty: they
    # have no names ("Temples #2").
    naming = models.JSONField(
        default=dict, blank=True,
        help_text="{style, trade, words, owner, patterns}; empty for no names.")
    # Which districts draw it (engine/districts.py): the district types'
    # weights per trade group.
    trade_group = models.CharField(
        max_length=20, choices=TradeGroup.choices, default=TradeGroup.SERVICE,
        help_text=_("What the business is about; district types draw businesses by trade group."))
    # A trade towns pushed out and downstream: smells, smoke, fire.
    nuisance = models.BooleanField(
        default=False,
        help_text=_("Smelly, smoky or dangerous (tanners, dyers, smelters): kept to the outer districts "
                    "and downstream."))
    # How it spreads over the districts (engine/districts.py).
    placement = models.CharField(
        max_length=20, choices=Placement.choices, default=Placement.QUARTER,
        help_text=_("In its trade's quarters: where the district types draw its trade group, clustering. In every "
                    "neighbourhood: with the people, as everyday places are (taverns, bakers, chapels, theatres). "
                    "At the market and the gates: where travellers arrive (inns, stables)."))
    # Streets where its businesses cluster are named after it ("Cooper":
    # Cooper Street, Cooper Lane).
    street = models.CharField(
        max_length=40, blank=True,
        help_text=_('The word streets of this trade are named after: "Cooper" gives Cooper Street, Cooper '
                    'Lane. Empty: its businesses never make a street of their own.'))
    # Its symbol on the town map (rules/map_symbols.py) and in the map's
    # legend, which has one line per symbol however many there are.
    symbol = models.CharField(
        max_length=20, blank=True, choices=symbol_choices, verbose_name=_("map symbol"),
        help_text=_("What marks these businesses on the town map. Types that share a symbol share a line "
                    "in the legend. Empty: no symbol."))
    # The daily schedules (engine/schedules.py): when it is open, which is
    # when its staff work, and who comes in the course of a day.
    hours = models.CharField(
        max_length=10, choices=OpeningHours.choices, default=OpeningHours.DAY,
        help_text=_("When it is open: its staff work then (unless their profession has hours of its own), and "
                    "customers come only then. Always open: the staff work in three shifts."))
    customers = models.CharField(
        max_length=15, blank=True, choices=Customers.choices,
        help_text=_("Who comes in the course of a day: for daily needs, a meal or drink, an evening out ... "
                    "Empty: nobody comes as a customer (a workshop that sells to traders, a mine). Holy sites "
                    "draw their faithful whatever is set here."))

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "business types"

    def clean(self):
        try:
            validate_stock(self.stock)
        except ValueError as error:
            raise ValidationError({"stock": str(error)})
        try:
            validate_guards(self.guards)
        except ValueError as error:
            raise ValidationError({"guards": str(error)})
        try:
            validate_naming(self.naming)
        except ValueError as error:
            raise ValidationError({"naming": str(error)})
        try:
            validate_stages(self.stages, TAGS)
        except ValueError as error:
            raise ValidationError({"stages": str(error)})
        if self.race_id and not self.stages:
            raise ValidationError({"stages": _("The building of a race needs at least one stage.")})
        if self.stages and not self.race_id:
            raise ValidationError({"race": _("Only the building of a race has stages: choose the race.")})
        if self.race_id and self.holy_site:
            raise ValidationError({"holy_site": _("The building of a race cannot be a holy site.")})
        staff = self.staff
        if (not isinstance(staff, list) or len(staff) != 2
                or not all(isinstance(n, int) and not isinstance(n, bool) for n in staff)
                or not 1 <= staff[0] <= staff[1]):
            raise ValidationError({"staff": "Staff must be [fewest, most] with 1 <= fewest <= most."})
        if self.slug:
            from .checks import check_business_type

            check_business_type(self)


class Spell(RulesEntity):
    """A D&D 3.5 spell (SRD). The description holds the spell text (markdown)."""

    school = models.CharField(max_length=20, blank=True)
    subschool = models.CharField(max_length=40, blank=True)
    descriptors = models.JSONField(default=list, blank=True)
    # Spell levels: {"sorcerer": 3, "wizard": 3} and {"fire": 2} (class and domain slugs).
    class_levels = models.JSONField(default=dict, blank=True)
    domain_levels = models.JSONField(default=dict, blank=True)
    components = models.CharField(max_length=100, blank=True)
    casting_time = models.CharField(max_length=100, blank=True)
    range = models.CharField(max_length=200, blank=True)
    # Target, effect and/or area: [{"label": "Area", "text": "20-ft.-radius spread"}].
    aim = models.JSONField(default=list, blank=True)
    duration = models.CharField(max_length=200, blank=True)
    saving_throw = models.CharField(max_length=200, blank=True)
    spell_resistance = models.CharField(max_length=100, blank=True)
    # The dice that grow with the caster level (engine/spell_rolls.py):
    # [{"label": "Fire damage", "dice": "min(CL,10)d6", "after": "words of the
    # description after which it is shown"}].
    rolls = models.JSONField(
        default=list, blank=True,
        help_text=_('Dice that grow with the caster level, e.g. [{"label": "Fire damage", '
                    '"dice": "min(CL,10)d6", "after": "per caster level (maximum 10d6)"}].'))

    class Meta:
        ordering = ["name"]

    def clean(self):
        try:
            validate_rolls(self.rolls)
        except ValueError as error:
            raise ValidationError({"rolls": str(error)})
        for name in ("class_levels", "domain_levels"):
            levels = getattr(self, name)
            if not isinstance(levels, dict) or not all(
                    isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 9
                    for v in levels.values()):
                raise ValidationError({name: 'Spell levels must be {"slug": 0 to 9}.'})


class Feat(RulesEntity):
    """A D&D 3.5 feat (SRD)."""

    # "General", "Metamagic", "Item Creation", "Special".
    types = models.JSONField(default=list, blank=True)
    # Can be chosen as a fighter bonus feat.
    fighter_bonus = models.BooleanField(default=False)
    prerequisites_text = models.TextField(blank=True)
    # Structured prerequisites (engine/feats.py), e.g. [{"ability": "str",
    # "minimum": 13}, {"feat": "power-attack"}, {"base_attack": 1}].
    prerequisites = models.JSONField(default=list, blank=True)
    benefit = models.TextField(blank=True)
    normal = models.TextField(blank=True)
    special = models.TextField(blank=True)
    # What the feat adds to spells (engine/effects.py, spell targets), e.g.
    # Spell Focus: [{"target": "spell_dc", "bonus": 1, "type": "untyped",
    # "spells": "choice"}].
    effects = models.JSONField(
        default=list, blank=True,
        help_text=_('Effects on spells, e.g. [{"target": "spell_dc", "bonus": 1, "type": "untyped", '
                    '"spells": "choice"}].'))

    class Meta:
        ordering = ["name"]

    def clean(self):
        try:
            validate_effects(self.effects)
        except ValueError as error:
            raise ValidationError({"effects": str(error)})


class BusinessWeightRule(WeightRule):
    """A weight rule attached to one business type. Its strength multiplies
    the number of businesses of that type (see engine/businesses.py)."""

    business_type = models.ForeignKey(
        BusinessType, on_delete=models.CASCADE, related_name="weight_rules")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business_type", "requires_tag", "forbids_tag", "boost_tag", "parameter"],
                name="unique_business_weight_rule",
            )
        ]



class TraitKind(models.TextChoices):
    BONUS = "bonus", _("Numeric bonus")
    SENSE = "sense", _("Sense")
    IMMUNITY = "immunity", _("Immunity")
    PROFICIENCY = "proficiency", _("Weapon or armor proficiency")
    EXTRAORDINARY = "extraordinary", _("Extraordinary ability")
    SPELL_LIKE = "spell_like", _("Spell-like ability")
    OTHER = "other", _("Other")


class RacialTrait(RulesEntity):
    """A special trait of a race: darkvision, a save bonus, a weapon proficiency.

    The description is always readable text. Numeric traits also carry
    effects (engine/effects.py), which the character sheet will apply.
    """

    kind = models.CharField(
        max_length=14, choices=TraitKind.choices, default=TraitKind.OTHER)
    effects = models.JSONField(
        default=list,
        blank=True,
        help_text='List of effects, e.g. [{"target": "skill.listen", "bonus": 2, "type": "racial"}].',
    )

    class Meta:
        ordering = ["name"]

    def clean(self):
        """JSON fields accept anything, so check the shape here."""
        try:
            validate_effects(self.effects)
        except ValueError as error:
            raise ValidationError({"effects": str(error)})


class ItemCategory(models.TextChoices):
    WEAPON = "weapon", _("Weapon")
    AMMUNITION = "ammunition", _("Ammunition")
    ARMOR = "armor", _("Armor")
    SHIELD = "shield", _("Shield")
    ARMOR_EXTRA = "armor_extra", _("Armor extra")
    GEAR = "gear", _("Adventuring gear")
    SUBSTANCE = "substance", _("Special substance (alchemical)")
    TOOL = "tool", _("Tool or skill kit")
    CLOTHING = "clothing", _("Clothing")
    FOOD = "food", _("Food, drink and lodging")
    MOUNT = "mount", _("Mount or animal")
    MOUNT_GEAR = "mount_gear", _("Mount gear")
    TRANSPORT = "transport", _("Transport")
    SERVICE = "service", _("Service or spellcasting")
    POISON = "poison", _("Poison")
    TRADE_GOOD = "trade_good", _("Trade good")
    MATERIAL = "material", _("Special material or masterwork")
    MAGIC = "magic", _("Magic item")


class Item(RulesEntity):
    """A piece of equipment, a service or a trade good (SRD equipment
    chapter, special materials and poisons). Kept for character equipment.

    The price is in copper pieces (1 gp = 100 cp) so that cheap things
    (a candle, 1 cp) are exact; where the SRD gives no plain price ("x2" for
    barding, "Caster level x 30 gp", "3 cp per mile", "special" for a shield
    used as a weapon), cost_cp is empty and cost_text says it. Weight works
    the same way (weight_lb, or weight_text such as "+10 lb.").
    """

    category = models.CharField(max_length=20, choices=ItemCategory.choices)
    # A finer grouping within the category, e.g. "martial one-handed" for a
    # weapon or "heavy" for armor.
    group = models.CharField(max_length=60, blank=True)
    cost_cp = models.PositiveBigIntegerField(null=True, blank=True)
    cost_text = models.CharField(max_length=60, blank=True)
    weight_lb = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    weight_text = models.CharField(max_length=40, blank=True)
    # What the category needs, e.g. a weapon: proficiency, use, damage_small,
    # damage_medium, critical, range_increment, damage_type, reach, double,
    # nonlethal; armor: armor_type, armor_bonus, max_dex, check_penalty,
    # spell_failure, speed_30, speed_20; a poison: delivery, save_dc,
    # initial_damage, secondary_damage; ammunition: used_with (weapon slugs);
    # a material: cost_modifiers. small_weighs_quarter: the SRD footnote for
    # gear made for Small characters.
    stats = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["category", "name"]

    @property
    def cost_display(self):
        """"15 gp", "5 sp", "1 cp", "1 gp 5 sp", or the cost text."""
        if self.cost_cp is None:
            return self.cost_text
        if self.cost_cp == 0:
            return "—"
        return format_cp(self.cost_cp)

    @property
    def weight_display(self):
        if self.weight_lb is None:
            return self.weight_text
        if not self.weight_lb:
            return "—"
        return f"{self.weight_lb.normalize():f} lb."


class PersonalItemCategory(models.TextChoices):
    KEEPSAKE = "keepsake", _("Keepsake")
    CHARM = "charm", _("Charm or superstition")
    RELIGIOUS = "religious", _("Religious")
    GAME = "game", _("Game")
    HABIT = "habit", _("Habit")
    FOOD = "food", _("Food")
    GROOMING = "grooming", _("Grooming")
    READING = "reading", _("Reading and writing")
    DOCUMENT = "document", _("Document")
    WORK = "work", _("Work")
    MAGIC = "magic", _("Magic")


class PersonalItem(RulesEntity):
    """Something a person carries that has no list price: a lock of hair, a
    lucky coin, a letter. Each inhabitant gets a few (engine/equipment.py),
    chosen by weight among those whose conditions they meet, with one of the
    details ("from a sibling in another town")."""

    category = models.CharField(max_length=20, choices=PersonalItemCategory.choices)
    base_weight = models.PositiveIntegerField(default=3)
    # Who can have it; all given conditions must hold. See rules/editor_help.py.
    conditions = models.JSONField(default=dict, blank=True)
    # Variants, one chosen per person; {deity}, {partner} and {profession}
    # are filled in.
    details = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["category", "name"]


class ResourceCategory(models.TextChoices):
    GRAIN = "grain", _("Grain and field crops")
    PRODUCE = "produce", _("Fruit and vegetables")
    LIVESTOCK = "livestock", _("Livestock")
    FISH = "fish", _("Fish and the sea")
    GAME = "game", _("Game and furs")
    TIMBER = "timber", _("Timber and plants")
    FUEL = "fuel", _("Fuel")
    STONE = "stone", _("Stone")
    CLAY = "clay", _("Clay")
    MINERALS = "minerals", _("Salt and minerals")
    METAL = "metal", _("Metals")
    PRECIOUS = "precious", _("Precious metals")
    GEMS = "gems", _("Gems")
    FIBRE = "fibre", _("Fibres")
    DYE = "dye", _("Dyes and pigments")
    HERBS = "herbs", _("Herbs")
    SPICE = "spice", _("Spices")
    DRINK = "drink", _("Water")
    MAGICAL = "magical", _("Magical")
    CREATURE = "creature", _("Creatures")


class Rarity(models.TextChoices):
    COMMON = "common", _("Common")
    UNCOMMON = "uncommon", _("Uncommon")
    RARE = "rare", _("Rare")
    LEGENDARY = "legendary", _("Legendary")


class Resource(RulesEntity):
    """A local resource: wheat, iron, pearls, a mithral lode. Every
    settlement draws a few by its terrain and climate, more the larger it is
    (engine/resources.py). A local resource makes its producer and user
    businesses more common and its goods cheaper; one the settlement's
    businesses need but lack is imported and dearer."""

    category = models.CharField(max_length=20, choices=ResourceCategory.choices)
    rarity = models.CharField(max_length=20, choices=Rarity.choices, default=Rarity.COMMON)
    # Where it is found: any one of the terrain/water tags and any one of the
    # climates; an empty list means anywhere.
    terrains = models.JSONField(default=list, blank=True)
    climates = models.JSONField(default=list, blank=True)
    # Business type slugs: those that win or work it (more of them where it
    # is local) and those that use it (a few more, and they need it).
    producers = models.JSONField(default=list, blank=True)
    users = models.JSONField(default=list, blank=True)
    # Words in stock entry names that are made from it, e.g. "iron", "nail".
    goods = models.JSONField(default=list, blank=True)
    # Everyone needs it (grain, salt, timber): demand follows the population.
    staple = models.BooleanField(default=False)

    class Meta:
        ordering = ["category", "name"]

    def clean(self):
        from engine.resources import validate_resource

        super().clean()
        try:
            validate_resource({
                "terrains": self.terrains, "climates": self.climates, "producers": self.producers,
                "users": self.users, "goods": self.goods,
            }, set(BusinessType.objects.values_list("slug", flat=True)))
        except ValueError as error:
            raise ValidationError(str(error))
        if self.slug:
            from .checks import check_resource

            check_resource(self)


def default_district_rings():
    return [1, 2]


class DistrictType(RulesEntity):
    """A kind of district: market, craft quarter, docks, slums, a racial
    quarter. A settlement from small town up draws its districts from them
    (engine/districts.py); they decide where a district lies, how wealthy
    it is and which businesses it draws."""

    base_weight = models.FloatField(
        default=1.0, validators=[MinValueValidator(0)],
        help_text=_("How common the type is among the districts, before its weight rules."))
    rings = models.JSONField(
        default=default_district_rings,
        help_text=_("Where it lies, the first preferred: 0 centre, 1 inner, 2 outer, 3 outside the walls."))
    wealth = models.PositiveSmallIntegerField(
        default=50, validators=[MaxValueValidator(100)],
        help_text=_("Its usual wealth, 0 (destitute) to 100 (opulent); the settlement's wealth slider "
                    "moves it."))
    wealth_spread = models.PositiveSmallIntegerField(
        default=10, validators=[MaxValueValidator(50)],
        help_text=_("How much the wealth of its districts varies (standard deviation)."))
    min_size = models.CharField(
        max_length=20, blank=True, choices=[(n, n) for n in COMMUNITY_SIZE_NAMES],
        help_text=_("The smallest settlement that has it; empty: from small town up."))
    minimum = models.PositiveSmallIntegerField(
        default=0, help_text=_("Every settlement where it is possible has at least this many."))
    max_count = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text=_("At most this many in a settlement; empty: no limit."))
    max_share = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)],
        help_text=_("At most this share of a settlement's districts (0.25 = a quarter); empty: no limit."))
    racial = models.BooleanField(
        default=False,
        help_text=_("The quarter of one race, made by the segregation slider rather than drawn."))
    waterfront = models.BooleanField(
        default=False, help_text=_("Lies on the water where there is any (docks)."))
    trades = models.JSONField(
        default=dict, blank=True,
        help_text=_('Weights per trade group of the businesses it draws, e.g. {"cloth": 3, "metal": 2}.'))
    names = models.JSONField(
        default=list, blank=True,
        help_text=_('Names for its districts; "{dir}" is its direction ("North"), "{race}" the race of a '
                    'racial quarter.'))
    # Its symbol on the town map (rules/map_symbols.py) and in its legend.
    symbol = models.CharField(
        max_length=20, blank=True, choices=symbol_choices, verbose_name=_("map symbol"),
        help_text=_("Drawn under the district's name on the town map. Empty: no symbol."))

    class Meta:
        ordering = ["name"]

    def clean(self):
        super().clean()
        try:
            validate_district_type({"rings": self.rings, "names": self.names, "trades": self.trades})
        except ValueError as error:
            raise ValidationError(str(error))


class DistrictTypeWeightRule(WeightRule):
    """A weight rule attached to one district type: how its weight among
    the districts changes with sliders and tags."""

    district_type = models.ForeignKey(DistrictType, on_delete=models.CASCADE, related_name="weight_rules")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["district_type", "requires_tag", "forbids_tag", "boost_tag", "parameter"],
                name="unique_district_type_weight_rule",
            )
        ]


class AbilityMethod(models.TextChoices):
    # The stored values must match engine/abilities.py.
    NPC_ARRAY = "npc_array", _(
        "Fixed arrays from the DMG (NPC classes 13, 12, 11, 10, 9, 8; PC classes 15, 14, 13, 12, 10, 8)"
    )
    ROLL_3D6 = "3d6", _("Roll 3d6 six times (harsh: most people are average)")
    ROLL_4D6 = "4d6", _("Roll 4d6 six times and drop the lowest die (heroic)")


class RulesSettings(models.Model):
    """Rules-wide settings, one row (pk 1). The superadmin edits them in the
    rules editor; the SRD reset puts them back to the defaults."""

    # How strongly local and imported resources move prices, in percent of
    # the standard effect (engine/resources.py): 0 switches it off.
    resource_price_strength = models.PositiveSmallIntegerField(
        default=100, validators=[MaxValueValidator(200)],
        help_text=_("How strongly local and imported resources change prices: 100% is the standard "
                    "effect, 0% switches it off, 200% doubles it."))
    # Districts (engine/districts.py): the most adults a district holds on
    # average; a settlement has its population / this many districts.
    inhabitants_per_district = models.PositiveIntegerField(
        default=3_000, validators=[MinValueValidator(200), MaxValueValidator(100_000)],
        help_text=_("Adult inhabitants per district: a settlement from small town up has its population "
                    "divided by this many districts (at least 2)."))
    # Businesses of one type in one district form a street from this many.
    street_minimum = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(2), MaxValueValidator(50)],
        help_text=_("How many businesses of one trade a district needs for them to form a street of "
                    "their own (Cooper Street)."))

    # How ability scores are generated (engine/abilities.py), for every
    # settlement; it was a setting of each user before.
    ability_method = models.CharField(
        max_length=12, choices=AbilityMethod.choices, default=AbilityMethod.NPC_ARRAY,
        help_text=_("How the people's ability scores are generated, in every settlement."))

    class Meta:
        verbose_name = "rules settings"
        verbose_name_plural = "rules settings"

    @classmethod
    def current(cls):
        settings, _created = cls.objects.get_or_create(pk=1)
        return settings


class Guild(RulesEntity):
    """A guild of related trades (engine/guilds.py). A settlement has one
    once it has `minimum` businesses of its types; its master, one of their
    owners, holds the Guildmaster office for it."""

    businesses = models.JSONField(default=list, blank=True)
    minimum = models.PositiveSmallIntegerField(
        default=6, validators=[MinValueValidator(1)],
        help_text=_("How many businesses of these types a settlement needs for the guild to form."))
    skill = models.CharField(
        max_length=100,
        help_text=_('The guild\'s skill, which its master holds as a second profession: '
                    '"Craft (blacksmithing)" or "Profession (merchant)".'))

    def clean(self):
        from engine.guilds import validate_guild

        super().clean()
        try:
            validate_guild({"businesses": self.businesses, "skill": self.skill},
                           set(BusinessType.objects.values_list("slug", flat=True)))
        except ValueError as error:
            raise ValidationError(str(error))
        # A business type belongs to one guild at most.
        others = Guild.objects.exclude(pk=self.pk)
        shared = {t for other in others for t in other.businesses} & set(self.businesses or ())
        if shared:
            raise ValidationError(f"Already in another guild: {sorted(shared)}")


class Familiar(RulesEntity):
    """A creature an arcane caster can call as a familiar (engine/familiars.py).

    The stat block is the SRD creature's; the familiar's own numbers (hit
    points, attacks, saves, skills, natural armor, Intelligence) follow from
    its master. Improved familiars need the Improved Familiar feat and an
    arcane caster level of at least `arcane_level`, and an alignment within
    one step of the master's on each axis.
    """

    improved = models.BooleanField(
        default=False, help_text=_("Only for a master with the Improved Familiar feat."))
    arcane_level = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)],
        help_text=_("The arcane caster level a master needs for this familiar."))
    alignment = models.CharField(
        max_length=2, blank=True,
        help_text=_('The familiar\'s alignment ("LE", "N"); empty for animals, which have none.'))
    weight = models.FloatField(
        default=10, validators=[MinValueValidator(0)],
        help_text=_("How often masters choose it, against the other familiars they may have."))
    boost_tags = models.JSONField(
        default=list, blank=True,
        help_text=_("Settlement tags where it is chosen twice as often."))
    size = models.CharField(max_length=20, default="Tiny")
    creature_type = models.CharField(max_length=100, default="Animal")
    hit_dice = models.CharField(max_length=60, blank=True)
    initiative = models.SmallIntegerField(default=0)
    speed = models.CharField(max_length=120, blank=True)
    ac = models.SmallIntegerField(default=10)
    ac_text = models.CharField(max_length=160, blank=True)
    bab = models.SmallIntegerField(default=0)
    grapple = models.SmallIntegerField(default=0)
    attack_text = models.CharField(max_length=200, blank=True)
    full_attack_text = models.CharField(max_length=300, blank=True)
    attacks = models.JSONField(
        default=list, blank=True,
        help_text=_('The full attack: [{"name", "count", "bonus", "kind", "damage"}].'))
    space_reach = models.CharField(max_length=60, blank=True)
    special_attacks = models.CharField(max_length=300, blank=True)
    special_qualities = models.CharField(max_length=400, blank=True)
    saves = models.JSONField(default=dict, blank=True, help_text=_('{"fort": 2, "ref": 4, "will": 1}'))
    abilities = models.JSONField(
        default=dict, blank=True, help_text=_('{"str": 3, "dex": 15, ...}; null for none.'))
    skills = models.JSONField(default=dict, blank=True, help_text=_('{"Hide": 14, "Spot": 3}: totals.'))
    feats = models.JSONField(default=list, blank=True)
    special_abilities = models.JSONField(
        default=list, blank=True, help_text=_('[{"name": "Poison (Ex)", "text": "..."}]'))
    master_benefit = models.CharField(
        max_length=200, blank=True, help_text=_("What the master gains while the familiar is near."))
    master_effects = models.JSONField(
        default=list, blank=True,
        help_text=_('The master\'s bonuses as effects: [{"target": "skill.listen", "bonus": 3, '
                    '"type": "untyped"}]; target "hp" for hit points.'))

    def clean(self):
        from engine.familiars import validate_familiar

        super().clean()
        try:
            validate_familiar({
                "alignment": self.alignment, "attacks": self.attacks, "saves": self.saves,
                "abilities": self.abilities, "skills": self.skills,
                "master_effects": self.master_effects, "boost_tags": self.boost_tags,
            })
        except ValueError as error:
            raise ValidationError(str(error))


class Infection(models.TextChoices):
    # The stored values must match engine/plague.py.
    CONTACT = "contact", _("Contact")
    INHALED = "inhaled", _("Inhaled")
    INGESTED = "ingested", _("Ingested")
    INJURY = "injury", _("Injury")


class DiseaseNumbers(models.Model):
    """What a disease does (engine/plague.py): shared by the rules' diseases
    and those a user makes for themselves (world.OwnDisease)."""

    infection = models.CharField(
        _("Infection"), max_length=10, choices=Infection.choices, default=Infection.CONTACT,
        help_text=_("How it is caught. It decides how the disease usually spreads."))
    dc = models.PositiveSmallIntegerField(
        _("Fortitude DC"), default=14, validators=[MinValueValidator(1), MaxValueValidator(60)])
    incubation = models.CharField(
        _("Incubation (days)"), max_length=20, default="1",
        help_text=_('Dice or a number: "1d3", "1".'))
    damage = models.CharField(
        _("Ability damage per day"), max_length=100, blank=True, default="1d4 Con",
        help_text=_('For example "1d4 Con" or "1d3 Dex, 1d3 Con". At Constitution 0 the victim dies; at 0 in '
                    "another ability they are helpless."))
    saves_to_recover = models.PositiveSmallIntegerField(
        _("Saves in a row to recover"), default=2, validators=[MaxValueValidator(10)],
        help_text=_("2 in the SRD. 0: saves prevent damage but never cure, only magic does."))
    magical = models.BooleanField(
        _("Magical"), default=False,
        help_text=_("Monks are immune to other diseases from 5th level, but not to this one; paladins are to both."))
    contagious_early = models.BooleanField(
        _("Contagious during incubation"), default=False,
        help_text=_("People pass it on before they feel ill."))

    class Meta:
        abstract = True

    def numbers(self):
        """As engine/plague.py takes it, and as an outbreak keeps it."""
        return {"name": self.name, **{field.name: getattr(self, field.name)
                                      for field in DiseaseNumbers._meta.get_fields()}}

    def clean(self):
        from engine.plague import validate_disease

        super().clean()
        try:
            validate_disease({"infection": self.infection, "damage": self.damage, "incubation": self.incubation})
        except ValueError as error:
            raise ValidationError(_("The dice or the ability are not understood: %(error)s") % {"error": error})

    @property
    def recovery_label(self):
        return self.saves_to_recover or _("only magic")


class Disease(DiseaseNumbers, RulesEntity):
    """A disease of the rules (SRD, Table: Diseases)."""


class PersonalityType(RulesEntity):
    """One of sixteen personality types (engine/personality.py): a letter of
    each pair I/E, S/N, T/F, J/P. Every inhabitant has one, drawn by its
    weight and how well it fits their alignment."""

    code = models.CharField(
        max_length=4, unique=True,
        help_text=_("Four letters, one of each pair: I/E, S/N, T/F, J/P (e.g. ISTJ)."))
    weight = models.FloatField(
        default=1, validators=[MinValueValidator(0)],
        help_text=_("How common the type is, against the others."))
    alignment_weights = models.JSONField(
        default=dict, blank=True,
        help_text=_('How much likelier the type is per alignment axis: {"lawful": 1.6, "chaotic": 0.6, '
                    '"good": 1.3, "evil": 0.7}; neutral counts 1.'))

    class Meta(RulesEntity.Meta):
        ordering = ["code"]

    def clean(self):
        from engine.personality import validate_personality

        super().clean()
        try:
            validate_personality(self.code, self.alignment_weights)
        except ValueError as error:
            raise ValidationError(str(error))

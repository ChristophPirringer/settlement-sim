import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from engine.demographics import community_size
from engine.marriage import may_have_children
from engine.parameters import (
    DERIVED_TAGS, MAX_POPULATION, MIN_POPULATION, TAG_GROUPS, TAGS, full_tags, shift_parameters, with_defaults,
)
from rules.map_symbols import symbol_choices
from rules.models import Alignment, CharacterClass, DiseaseNumbers

# The largest seed we accept: it must fit in a PositiveIntegerField on every database.
MAX_SEED = 2**31 - 1


def generate_seed():
    """A random seed in the range a PositiveIntegerField can store."""
    return secrets.randbelow(MAX_SEED + 1)


# People deleted in one go. Django clears the links to them (partner, parents,
# owner ...) in a single query with a value for each: SQLite takes 32,766.
PEOPLE_AT_ONCE = 5000


def delete_people(settlement):
    """Delete everyone of a settlement, however many there are. Part of a
    transaction of the caller's."""
    people = Person.records.filter(settlement=settlement).order_by("pk")
    people.update(partner=None, mother=None, father=None)
    while numbers := list(people.values_list("pk", flat=True)[:PEOPLE_AT_ONCE]):
        Person.records.filter(pk__in=numbers).delete()


class SettlementQuerySet(models.QuerySet):
    def delete(self):
        with transaction.atomic():
            for settlement in self:
                delete_people(settlement)
            return super().delete()

    delete.alters_data = True
    delete.queryset_only = True


class Settlement(models.Model):
    """The inputs that define one settlement.

    Everything else about it (people, businesses, temples...) will be
    generated from these inputs plus the seed.
    """

    objects = SettlementQuerySet.as_manager()

    # CASCADE: deleting a user also deletes their settlements (with very large
    # ones: delete the settlements first, as accounts/admin.py does).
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

    # Resources picked by hand: always local, suitable or not. With
    # resources_only, no others are drawn (engine/resources.py).
    chosen_resources = models.ManyToManyField(
        "rules.Resource", blank=True, related_name="chosen_by"
    )
    resources_only = models.BooleanField(default=False)
    # The owner's opt-in: criminal organizations among the groups
    # (engine/organizations.py).
    criminal_groups = models.BooleanField(default=False)

    # A fingerprint of the inputs the stored people were generated from.
    # If the inputs change, the people are outdated (see world/generation.py).
    people_fingerprint = models.CharField(max_length=64, blank=True)
    # The fingerprint the stored districts were made from (world/districts.py)
    # and the town's frame: walls, water side, river (engine/districts.py).
    districts_fingerprint = models.CharField(max_length=64, blank=True)
    layout = models.JSONField(default=dict, blank=True)
    # The owner's layout choices (engine/districts.py LAYOUT_OPTIONS): walls,
    # castle, districts outside the walls, gates; a missing key means
    # "decide for me".
    layout_options = models.JSONField(default=dict, blank=True)
    # The town map's geometry (engine/townmap.py) and the districts
    # fingerprint it was drawn for (world/townmap.py).
    map_data = models.JSONField(default=dict, blank=True)
    map_fingerprint = models.CharField(max_length=64, blank=True)
    # Who lives and works in which building of the map: {"fingerprint",
    # "lots": {lot index: {"b": business id, "h": [household numbers]}}}.
    homes_data = models.JSONField(default=dict, blank=True)
    # How often plot hooks were drawn since the people were generated
    # (world/hooks.py); 0: not yet.
    hook_draws = models.PositiveIntegerField(default=0)
    # The coat of arms (world/heraldry.py): {"draw": n}, and "design" once
    # edited by hand.
    arms = models.JSONField(default=dict, blank=True)
    # The town's day on the map and the people's pages (world/schedules.py):
    # the plans follow from it and are never stored. "New day" counts on.
    day = models.PositiveIntegerField(default=1)
    # The tutorial's example town (core/tutorial.py, example_town): each
    # user who asks for it gets their own copy, made from the same seed.
    example = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]  # most recently changed first

    def delete(self, *args, **kwargs):
        with transaction.atomic():
            delete_people(self)
            return super().delete(*args, **kwargs)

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

        unknown = set(self.tags) - set(TAGS) - set(DERIVED_TAGS)
        if unknown:
            raise ValidationError(f"Unknown tag(s): {sorted(unknown)}")
        if len(set(self.tags) & set(TAG_GROUPS["climate"][1])) > 1:
            raise ValidationError("Choose one climate.")

    @property
    def chosen_parameters(self):
        """The sliders as chosen, with 50 filled in for any that are missing."""
        return with_defaults(self.parameters)

    @property
    def effective_parameters(self):
        """The sliders as the generator uses them: as chosen, moved by the
        settlement's conditions (engine.parameters.CONDITION_SHIFTS)."""
        return shift_parameters(with_defaults(self.parameters), self.tag_set)

    @property
    def tag_set(self):
        """The tags as a set, the form the engine expects: as chosen, plus
        "water" for any water and the default climate (temperate)."""
        return full_tags(self.tags)

    @property
    def size_class(self):
        """The DMG community size, e.g. "Large town"."""
        return community_size(self.population)


class Sex(models.TextChoices):
    # The stored values must match engine/people.py.
    FEMALE = "female", "Female"
    MALE = "male", "Male"


class AgeGroup(models.TextChoices):
    # The stored values must match engine/people.py (and engine/families.py
    # for children).
    CHILD = "child", "Child"
    ADULT = "adult", "Adult"
    MIDDLE = "middle", "Middle age"
    OLD = "old", "Old"
    VENERABLE = "venerable", "Venerable"


class MaritalStatus(models.TextChoices):
    # The stored values must match engine/marriage.py.
    SINGLE = "single", "Single"
    COURTING = "courting", "Courting"
    MARRIED = "married", "Married"
    WIDOWED = "widowed", "Widowed"


class Presence(models.TextChoices):
    # The stored values must match engine/families.py.
    RESIDENT = "resident", "Inhabitant"
    CHILD = "child", "Child living here"
    AWAY = "away", "Lives elsewhere"
    DECEASED = "deceased", "Deceased"


class ResidentManager(models.Manager):
    """Only the adult inhabitants: the people counted in the population.

    It is Person's default manager, so settlement.people and Person.objects
    see inhabitants only. Person.records sees every record, family members
    included (children, relatives elsewhere, the dead).
    """

    def get_queryset(self):
        return super().get_queryset().filter(presence=Presence.RESIDENT)


# The parts of Person.spellcasting that are stored: the spell list and the
# person's own choices. The rest (per day, caster level...) is worked out.
STORED_SPELLCASTING = ("list", "known", "spellbook", "domains")


def stored_spellcasting(magic):
    """Person.spellcasting as stored: only the list and the choices, of the
    main casting class and of the others under "more" (multiclass)."""
    magic = magic or {}
    more = [kept for kept in map(stored_spellcasting, magic.get("more") or ()) if kept]
    kept = ({key: magic[key] for key in STORED_SPELLCASTING if magic.get(key)}
            if any(magic.get(key) for key in ("known", "spellbook", "domains")) else {})
    if more:
        kept = {"list": magic.get("list", ""), **kept, "more": more}
    return kept


class Person(models.Model):
    """One person of a settlement's families.

    Most are adult inhabitants (presence "resident"), with a full character.
    The others are light records that complete the family trees: children
    under adult age, relatives who live elsewhere and the dead. They have a
    name, race, sex and age (for the dead: age at death), but no class,
    abilities, skills or job, and they are not counted in the population.
    """

    # The first manager is the default: inhabitants only (see ResidentManager).
    objects = ResidentManager()
    records = models.Manager()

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

    # Names come from the race's naming profile (engine/names.py). Family
    # names follow the family lines (engine/families.py).
    given_name = models.CharField(max_length=40, blank=True, default="")
    family_name = models.CharField(max_length=40, blank=True, default="")
    # The family name the person was born with; family_name is the one they go
    # by now (a spouse who married in takes the couple's name).
    birth_family_name = models.CharField(max_length=40, blank=True, default="")

    # Class and level (engine/classes.py). Empty for people generated before
    # classes existed: generate them again. PROTECT: a class that still has
    # people cannot be deleted.
    character_class = models.ForeignKey(
        "rules.CharacterClass", on_delete=models.PROTECT, null=True, blank=True,
        related_name="people",
    )
    level = models.PositiveSmallIntegerField(default=1)
    # The class path in the order taken (multiclassing, prestige classes):
    # [{"class": "wizard", "levels": 7}, {"class": "loremaster", "levels": 3}].
    # character_class is the first class (the starting class: quotas, jobs and
    # the settlement page go by it) and level the total character level.
    # Empty for light records.
    class_levels = models.JSONField(default=list, blank=True)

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
    # What the person owns, in gp: gear, goods and savings (engine/wealth.py).
    wealth_gp = models.PositiveIntegerField("wealth (gp)", default=0)
    # What the person owns (engine/equipment.py): [{"slug", "count",
    # "masterwork"}] of rules.Item, and personal items without a price:
    # [{"slug", "detail"}] of rules.PersonalItem. Wealth not spent on
    # equipment is coins and savings.
    equipment = models.JSONField(default=list, blank=True)
    personal_items = models.JSONField(default=list, blank=True)
    # Languages spoken: the race's own plus bonus languages for Intelligence.
    languages = models.JSONField(default=list, blank=True)

    # Marital status and partner (engine/marriage.py). A married or courting
    # person has a partner with the same status, and the link goes both ways.
    # Couples can be of mixed or the same sex. A widowed person's late spouse
    # is a deceased light record.
    marital_status = models.CharField(
        max_length=8, choices=MaritalStatus.choices, default=MaritalStatus.SINGLE)
    partner = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    presence = models.CharField(
        max_length=8, choices=Presence.choices, default=Presence.RESIDENT)
    # For the dead: how many years ago they died (age is then the age at death).
    died_years_ago = models.PositiveSmallIntegerField(null=True, blank=True)

    # Parents (engine/families.py): inhabitants or light records. Children
    # are found through these links. A widowed person's partner is their late
    # spouse.
    mother = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    father = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    # The deity the person follows (engine/faiths.py), or none. PROTECT: a
    # deity that still has followers cannot be deleted.
    deity = models.ForeignKey(
        "rules.Deity", null=True, blank=True, on_delete=models.PROTECT, related_name="followers")

    # Alignment code (engine/alignment.py): "LG", "N", ...; blank for light
    # records, who are not generated in detail.
    alignment = models.CharField(max_length=2, choices=Alignment.choices, blank=True)

    # Skill ranks (engine/skills.py): {"Profession (miller)": 4, "Spot": 1.5}.
    skills = models.JSONField(default=dict, blank=True)

    # Feats (engine/feats.py): [{"slug": "weapon-focus", "choice": "longsword",
    # "source": "level"}], in the order they were gained.
    feats = models.JSONField(default=list, blank=True)
    # Class features at the person's level (engine/class_features.py):
    # [{"name": "Rage 2/day", "slug": "rage-ex", "level": 4}].
    class_features = models.JSONField(default=list, blank=True)
    # Spellcasting (engine/spellcasting.py), empty for non-casters:
    # {"list": "cleric", "caster_level": 3, "ability": "wis", "per_day":
    # [{"level": 0, "count": 4, "domain": 0}, ...], "known": {"1": [slugs]},
    # "spellbook": {...}, "domains": ["sun", "healing"], "style": "prepared"}.
    spellcasting = models.JSONField(default=dict, blank=True)
    # The slug of the person's familiar (rules.Familiar, engine/familiars.py),
    # or empty. A slug, not a link: deleting a familiar from the rules leaves
    # the person without its stat block rather than failing.
    familiar = models.CharField(max_length=100, blank=True, default="")
    # Personality type (engine/personality.py), drawn for every inhabitant
    # from their alignment. SET_NULL: deleting a type leaves people without one.
    personality = models.ForeignKey(
        "rules.PersonalityType", null=True, blank=True, on_delete=models.SET_NULL, related_name="people")
    # True once the person's relationships are made (world/relationships.py):
    # for the notable people when the settlement is generated, for everyone
    # else when their page or sheet is first opened.
    related = models.BooleanField(default=False)
    # False for an inhabitant stored without details (skills, feats, spells,
    # familiar, equipment, personal items, languages): they are made the
    # first time the character sheet is opened (world/details.py).
    detailed = models.BooleanField(default=True)
    # True once the person's secrets are drawn (world/secrets.py): the first
    # time their page is opened.
    secrets_made = models.BooleanField(default=False)

    # Job (engine/employment.py): a profession, and for business staff the
    # business they work at. Commoners without a business job farm or labour;
    # others without a fitting job have no profession. PROTECT: a profession
    # that people still have cannot be deleted.
    profession = models.ForeignKey(
        "rules.Profession", null=True, blank=True, on_delete=models.PROTECT,
        related_name="people")
    workplace = models.ForeignKey(
        "Business", null=True, blank=True, on_delete=models.SET_NULL, related_name="staff")
    # The organized group they belong to (engine/organizations.py), and
    # their rank in it (engine.organizations.RANKS keys, or a plain
    # member's word).
    organization = models.ForeignKey(
        "Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="members")
    organization_rank = models.CharField(max_length=30, blank=True)

    # Where they live (engine/households.py): their household (a number per
    # settlement; children living here share their parents') and its
    # district. Empty below small town, for relatives elsewhere and the dead.
    household = models.PositiveIntegerField(null=True, blank=True)
    district = models.ForeignKey(
        "District", null=True, blank=True, on_delete=models.SET_NULL, related_name="residents")

    # Changed by hand on the character sheet (world/sheet.py). Generating the
    # settlement's people again asks first, because it replaces them.
    edited = models.BooleanField(default=False)
    # The owner had the portrait drawn (world/looks.py); the picture itself
    # follows from the seed and is not stored.
    has_portrait = models.BooleanField(default=False)
    # "Another day" on their page (world/schedules.py): a day number of their
    # own, kept until the town's day changes. Empty: the town's day.
    day = models.PositiveIntegerField(null=True, blank=True)

    def save(self, *args, **kwargs):
        # What follows from class, level and scores is not stored: class
        # features, and of spellcasting all but the spell list and the
        # person's choices (world/sheet.py recompute works them out). The
        # object keeps them in memory.
        # A single-class path follows class and level (hand edits change those).
        if self.character_class_id and len(self.class_levels or ()) <= 1:
            self.class_levels = [{"class": self.character_class.slug, "levels": self.level}]
        derived = (self.class_features, self.spellcasting)
        self.class_features = []
        self.spellcasting = stored_spellcasting(self.spellcasting)
        try:
            super().save(*args, **kwargs)
        finally:
            self.class_features, self.spellcasting = derived

    @property
    def class_path(self):
        """The class path ([{"class", "levels"}]), also for people stored
        before class paths existed."""
        if len(self.class_levels or ()) > 1:
            return self.class_levels
        # A single class: as the class and level fields are now (a sheet
        # edit may have changed them since the path was saved).
        if self.character_class_id:
            return [{"class": self.character_class.slug, "levels": self.level}]
        return []

    @property
    def is_multiclass(self):
        return len(self.class_path) > 1

    @property
    def class_steps(self):
        """[(CharacterClass, levels)]: the levels in each class, in the order
        first taken (a class taken again later counts together)."""
        if not self.character_class_id:
            return []
        if not self.is_multiclass:
            return [(self.character_class, self.level)]
        totals = {}
        for step in self.class_path:
            totals[step["class"]] = totals.get(step["class"], 0) + step["levels"]
        found = {cls.slug: cls for cls in CharacterClass.objects.filter(slug__in=totals)}
        return [(found[slug], levels) for slug, levels in totals.items() if slug in found]

    @property
    def class_path_named(self):
        """[(class name, levels)] in the order the levels were taken."""
        names = {cls.slug: cls.name for cls, _levels in self.class_steps}
        return [(names.get(step["class"], step["class"]), step["levels"]) for step in self.class_path]

    @property
    def class_label(self):
        """"Fighter 3" or "Fighter 3 / Rogue 2"."""
        return " / ".join(f"{cls.name} {levels}" for cls, levels in self.class_steps)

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

    @property
    def is_resident(self):
        return self.presence == Presence.RESIDENT

    @property
    def is_deceased(self):
        return self.presence == Presence.DECEASED

    @property
    def birth_years_ago(self):
        """Years since birth (for the dead too)."""
        return self.age + (self.died_years_ago or 0)

    @property
    def can_have_children(self):
        """Whether this person's couple can have children: married and of
        mixed sex. Load the partner with select_related("partner")."""
        partner = self.partner if self.partner_id else None
        return may_have_children(
            self.marital_status, self.sex, partner.sex if partner else None)

    def __str__(self):
        return f"{self.settlement} #{self.number}"


class District(models.Model):
    """One district of a settlement from small town up (engine/districts.py,
    world/districts.py): its type, where it lies, how wealthy it is and how
    many adults live there. Made from the settlement's inputs and figures,
    not from its people, so every settlement up to 2,000,000 has them."""

    RING_NAMES = {0: _("Centre"), 1: _("Inner"), 2: _("Outer"), 3: _("Outside the walls")}

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="districts")
    # 1, 2, 3, ... from the centre outwards.
    number = models.PositiveIntegerField()
    # PROTECT: a district type that settlements still use cannot be deleted.
    district_type = models.ForeignKey("rules.DistrictType", on_delete=models.PROTECT, related_name="districts")
    # The race of a racial quarter.
    race = models.ForeignKey("rules.Race", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=120)
    # 0 centre, 1 inner, 2 outer, 3 outside the walls.
    ring = models.PositiveSmallIntegerField()
    # Its direction from the centre in degrees, 0 east, anticlockwise.
    angle = models.FloatField(default=0)
    wealth = models.PositiveSmallIntegerField()
    adults = models.PositiveIntegerField()
    # The numbers of the districts it borders.
    neighbours = models.JSONField(default=list, blank=True)
    # How many businesses of each type it has: {type slug: count}.
    businesses = models.JSONField(default=dict, blank=True)
    # Changed by hand (see Person.edited).
    edited = models.BooleanField(default=False)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["settlement", "number"], name="unique_district_number"),
        ]

    def __str__(self):
        return self.name

    @property
    def ring_name(self):
        return self.RING_NAMES.get(self.ring, self.ring)

    @property
    def direction(self):
        from engine.districts import direction

        return "" if self.ring == 0 else _(direction(self.angle))

    @property
    def business_total(self):
        return sum((self.businesses or {}).values())

    @property
    def wealth_label(self):
        """How the wealth reads: "Destitute" to "Opulent"."""
        for limit, label in ((15, _("Destitute")), (35, _("Poor")), (55, _("Modest")), (75, _("Prosperous")),
                             (90, _("Rich"))):
            if self.wealth < limit:
                return label
        return _("Opulent")


class Street(models.Model):
    """A street of one trade in a district: where at least a few of its
    businesses cluster ("Cooper Street"). Its businesses lie along it; the
    town map draws it as a road through the district."""

    district = models.ForeignKey(District, on_delete=models.CASCADE, related_name="streets")
    business_type = models.ForeignKey("rules.BusinessType", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=120)
    # How many businesses of the trade lie along it.
    count = models.PositiveIntegerField(default=0)
    # Renamed by hand: the name is kept when the districts are made again.
    edited = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["district", "business_type"], name="unique_street_trade"),
        ]

    def __str__(self):
        return self.name


class Business(models.Model):
    """One business of a generated settlement: "Mills #2", its owner and staff.

    Generated together with the people (world/generation.py). The staff are
    the people whose workplace it is; the owner is one of them.
    """

    settlement = models.ForeignKey(
        Settlement, on_delete=models.CASCADE, related_name="businesses")
    # PROTECT: a business type that settlements still use cannot be deleted.
    business_type = models.ForeignKey(
        "rules.BusinessType", on_delete=models.PROTECT, related_name="businesses")
    # 1, 2, 3, ... within its type in this settlement.
    number = models.PositiveIntegerField()
    owner = models.ForeignKey(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_businesses")
    # Holy sites (shrines, temples, ...) are dedicated to a deity; their staff
    # follow it. PROTECT: a deity with holy sites cannot be deleted.
    deity = models.ForeignKey(
        "rules.Deity", null=True, blank=True, on_delete=models.PROTECT, related_name="holy_sites")
    # Its name (engine/business_names.py); empty for one without.
    name = models.CharField(max_length=120, blank=True)
    # How well it does (engine/stock.py): -2 failing to +2 thriving.
    fortune = models.SmallIntegerField(default=0, choices=[
        (-2, _("Failing")), (-1, _("Struggling")), (0, _("Getting by")), (1, _("Doing well")), (2, _("Thriving"))])
    # Who it is for (engine/stock.py, business_standing): mostly its
    # district's wealth, so a theatre is a plain one in a poor quarter and a
    # splendid one in a rich one.
    standing = models.SmallIntegerField(default=0, choices=[
        (-2, _("Humble")), (-1, _("Plain")), (0, _("Respectable")), (1, _("Fine")), (2, _("Splendid"))])
    # Changed by hand (see Person.edited).
    edited = models.BooleanField(default=False)
    # Where it is (world/districts.py): its district and, where its trade
    # clusters there, its street.
    district = models.ForeignKey(District, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="business_rows")
    street = models.ForeignKey(Street, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="business_rows")

    class Meta:
        ordering = ["business_type__name", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["settlement", "business_type", "number"], name="unique_business_number"),
        ]

    def __str__(self):
        if self.name:
            return f"{self.name} ({self.business_type.name})"
        if self.deity_id:
            return f"{self.business_type.name} #{self.number} ({self.deity.name})"
        return f"{self.business_type.name} #{self.number}"



class StockEntry(models.Model):
    """One thing a business has for sale (engine/stock.py). The text and
    price are copied from the catalogue, so a business keeps its stock when
    the catalogue changes; item links an SRD item it came from."""

    class Tier(models.TextChoices):
        POOR = "poor", _("Plain")
        AVERAGE = "average", _("Good")
        RICH = "rich", _("Fine")

    class Kind(models.TextChoices):
        GOODS = "goods", _("Goods")
        MENU = "menu", _("Food and drink")
        MAGIC = "magic", _("Magic")
        SERVICE = "service", _("Services")
        EVENT = "event", _("Shows and bouts")
        FEE = "fee", _("Fees and dues")

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="stock")
    position = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    tier = models.CharField(max_length=10, choices=Tier.choices, default=Tier.POOR)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.GOODS)
    unit = models.CharField(max_length=50, blank=True)
    price_cp = models.PositiveIntegerField(default=0)
    # Goods and magic are counted; None for services and food.
    quantity = models.PositiveIntegerField(null=True, blank=True)
    skill = models.CharField(max_length=100, blank=True)
    dc = models.PositiveSmallIntegerField(null=True, blank=True)
    masterwork = models.BooleanField(default=False)
    item = models.ForeignKey("rules.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # "local": made from a local resource (cheaper); "import": from one the
    # settlement lacks (dearer); "" neither (engine/resources.py).
    origin = models.CharField(max_length=10, blank=True, default="",
                              choices=[("", "—"), ("local", _("local")), ("import", _("imported"))])

    class Meta:
        ordering = ["business", "position"]

    def __str__(self):
        return self.name

    @property
    def price_text(self):
        from engine.wealth import format_cp
        return format_cp(self.price_cp) if self.price_cp else _("on request")


class Vacancy(models.TextChoices):
    """Why a seat has no holder (engine/roles.py)."""
    NONE = "", _("Held")
    DIED = "died", _("The previous holder died recently")
    LEFT = "left", _("The previous holder left")
    CONTESTED = "contested", _("The office is contested")
    UNFILLED = "unfilled", _("No suitable candidate")


class Office(models.Model):
    """One seat of a settlement role (rules.Role): "Village council, seat 3"
    and who holds it, or why it is vacant. Generated with the people."""

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="offices")
    # PROTECT: a role that settlements still use cannot be deleted.
    role = models.ForeignKey("rules.Role", on_delete=models.PROTECT, related_name="offices")
    seat = models.PositiveSmallIntegerField(default=1)
    holder = models.ForeignKey(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="offices")
    vacancy = models.CharField(max_length=10, choices=Vacancy.choices, blank=True)
    # For "died": the late holder (a deceased record).
    predecessor = models.ForeignKey(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="former_offices")
    # Changed by hand (see Person.edited).
    edited = models.BooleanField(default=False)
    # For a Guildmaster seat: the guild it heads (engine/guilds.py).
    guild = models.ForeignKey("rules.Guild", null=True, blank=True, on_delete=models.PROTECT,
                              related_name="offices")

    class Meta:
        ordering = ["role__name", "seat"]
        constraints = [
            models.UniqueConstraint(fields=["settlement", "role", "seat"], name="unique_office_seat"),
        ]

    def __str__(self):
        return f"{self.role.name} #{self.seat}"

    @property
    def title(self):
        """The role's name, with the guild for a guildmaster: "Guildmaster
        (Smiths' Guild)"."""
        return f"{self.role.name} ({self.guild.name})" if self.guild_id else self.role.name


class Organization(models.Model):
    """An organized group of the settlement (engine/organizations.py): a
    mercenary company, the city watch, a criminal organization or an
    adventuring party. Its members are people of the settlement
    (Person.organization, with their rank). Generated with the people."""

    class Kind(models.TextChoices):
        MERCENARIES = "mercenaries", _("Mercenary company")
        WATCH = "watch", _("City watch")
        CRIMINALS = "criminals", _("Criminal organization")
        ADVENTURERS = "adventurers", _("Adventuring party")

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="organizations")
    # 1, 2, 3, ... in the settlement.
    number = models.PositiveIntegerField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    name = models.CharField(max_length=120)
    # Where it is based: its business (a company's, the watch house, a
    # party's inn or tavern), if any.
    base = models.ForeignKey(Business, null=True, blank=True, on_delete=models.SET_NULL, related_name="organizations")
    # Changed by hand (see Person.edited).
    edited = models.BooleanField(default=False)

    class Meta:
        ordering = ["kind", "number"]
        constraints = [models.UniqueConstraint(fields=["settlement", "number"], name="unique_organization_number")]

    def __str__(self):
        return self.name


class Relationship(models.Model):
    """How one inhabitant sees another (engine/relationships.py): a close
    friend, amicable, adverse or hostile. One-sided: the other person's view
    of them is their own row, or none. Made once per person (Person.related)."""

    class Category(models.TextChoices):
        # The stored values must match engine/relationships.py.
        CLOSE = "close", _("Close friend")
        AMICABLE = "amicable", _("Amicable")
        ADVERSE = "adverse", _("Adverse")
        HOSTILE = "hostile", _("Hostile")

    class Source(models.TextChoices):
        WORK = "work", _("Work")
        FAMILY = "family", _("Extended family")
        CLASS = "class", _("Same class")
        CITIZEN = "citizen", _("Fellow inhabitant")

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="relationships")
    other = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="regarded_by")
    category = models.CharField(max_length=10, choices=Category.choices)
    source = models.CharField(max_length=10, choices=Source.choices)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "other"], name="one_view_per_pair")]
        ordering = ["person", "category", "other"]

    def __str__(self):
        return f"{self.person} -> {self.other}: {self.category}"


class Secret(models.Model):
    """Something an inhabitant hides (engine/secrets.py). The texts hold
    tokens for the people they name ("[[confidant|full]]"); people gives
    their indexes by role."""

    class Severity(models.TextChoices):
        # The stored values must match engine/secrets.py.
        EMBARRASSING = "embarrassing", _("Embarrassing")
        RUINOUS = "ruinous", _("Ruinous")
        DEADLY = "deadly", _("Deadly")

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="secrets")
    number = models.PositiveIntegerField()
    severity = models.CharField(max_length=15, choices=Severity.choices)
    text = models.TextField()
    knows = models.TextField(blank=True)
    consequence = models.TextField(blank=True)
    contrary = models.BooleanField(default=False)  # against the grain of how they seem
    people = models.JSONField(default=dict, blank=True)
    draw = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["person", "number"], name="unique_secret_number")]

    def __str__(self):
        return f"{self.person}: {self.text[:40]}"


class GenerationJob(models.Model):
    """Generating a large settlement's people in the background (world/jobs.py):
    one row per settlement, the latest run. It outlives the browser: the
    settlement's page shows how far it has come and where it ended."""

    class Status(models.TextChoices):
        RUNNING = "running", _("Running")
        DONE = "done", _("Done")
        FAILED = "failed", _("Failed")
        INTERRUPTED = "interrupted", _("Interrupted")

    settlement = models.OneToOneField(Settlement, on_delete=models.CASCADE, related_name="generation_job")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING)
    share = models.FloatField(default=0)
    text = models.CharField(max_length=200, blank=True)
    error = models.TextField(blank=True)
    count = models.PositiveIntegerField(null=True, blank=True)
    # The server process running it: a job of a process that is gone (the
    # server was restarted) was interrupted.
    process = models.CharField(max_length=32, blank=True)
    started_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.settlement}: {self.status}"


NOTE_LENGTH = 10000  # characters in one note


class MarkKind(models.TextChoices):
    PERSON = "person", _("Person")
    BUSINESS = "business", _("Business")
    DISTRICT = "district", _("District")
    BUILDING = "building", _("Building")
    PLACE = "place", _("Place")
    HOOK = "hook", _("Hook")


class Mark(models.Model):
    """What bookmarks and notes share: they stay with the settlement when its
    people are generated again, so they hold no link to a person's or
    business's row (world/marks.py explains key, trace and lost)."""

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="%(class)ss")
    kind = models.CharField(max_length=10, choices=MarkKind.choices)
    key = models.CharField(max_length=120)
    label = models.CharField(max_length=200)
    trace = models.CharField(max_length=300, blank=True)
    lost = models.BooleanField(default=False)
    created_at = models.DateTimeField(_("Written on"), default=timezone.now)  # a note's can be edited

    class Meta:
        abstract = True
        ordering = ["kind", "label", "pk"]
        constraints = [
            # One per target; a lost one may share its key with a newer one.
            models.UniqueConstraint(fields=["settlement", "kind", "key"], condition=models.Q(lost=False),
                                    name="unique_%(class)s_target"),
        ]

    def __str__(self):
        return f"{self.settlement}: {self.label}"


class Bookmark(Mark):
    """Something the owner wants to find again."""


class Note(Mark):
    """What the owner wrote about a person or a business."""

    text = models.TextField(_("Note"), max_length=NOTE_LENGTH)


MARKERS_MOST = 500  # on one map


class Hook(models.Model):
    """A plot hook (engine/hooks.py, world/hooks.py). The texts hold tokens
    for the names of its HookLinks ("[[culprit|given]]")."""

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="hooks")
    number = models.PositiveIntegerField()
    draw = models.PositiveIntegerField(default=0)  # which draw it comes from (Settlement.hook_draws)
    kind = models.CharField(max_length=40)  # engine/hook_wording.py KINDS
    title = models.CharField(max_length=200)
    situation = models.TextField()
    truth = models.TextField()
    clue = models.TextField(blank=True)
    stakes = models.TextField(blank=True)
    # [{"text", "verdict": true, half or false, "where": how it is heard,
    # "place": the role of the business or "", "dc"}]
    rumours = models.JSONField(default=list, blank=True)
    # The owner has played it: it stays when others are drawn.
    used = models.BooleanField(default=False)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["settlement", "number"], name="unique_hook_number")]

    def __str__(self):
        return f"{self.settlement}: {self.title}"


class HookLink(models.Model):
    """Someone or something a hook names. key, label, trace and lost are as
    for a bookmark (world/marks.py), which keeps them up to date."""

    hook = models.ForeignKey(Hook, on_delete=models.CASCADE, related_name="links")
    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="+")
    role = models.CharField(max_length=20)  # "seeker", "culprit", "shop", "rumour0", ...
    kind = models.CharField(max_length=10, choices=MarkKind.choices)
    key = models.CharField(max_length=120)
    label = models.CharField(max_length=200, blank=True)
    short = models.CharField(max_length=200, blank=True)  # a given name, or a business in a sentence
    trace = models.CharField(max_length=300, blank=True)
    lost = models.BooleanField(default=False)

    class Meta:
        ordering = ["pk"]
        indexes = [models.Index(fields=["settlement", "kind", "key"], name="hook_link_target")]
        constraints = [models.UniqueConstraint(fields=["hook", "role"], name="unique_hook_role")]

    def __str__(self):
        return f"{self.role}: {self.label}"


class OwnDisease(DiseaseNumbers):
    """A disease a user made for themselves; only they see and use it."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owndiseases")
    name = models.CharField(_("Name"), max_length=100)
    description = models.TextField(_("Description"), blank=True, max_length=2000)

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self):
        return self.name


class Outbreak(models.Model):
    """A plague or a cult in a settlement (world/outbreaks.py, world/cults.py):
    where it starts, its settings and, once worked out, whom it reached when.
    It changes nothing in the settlement until the owner applies a day (for a
    cult: a week) of it."""

    class What(models.TextChoices):
        PLAGUE = "plague", _("Disease")
        CULT = "cult", _("Cult")

    what = models.CharField(max_length=6, choices=What.choices, default=What.PLAGUE)
    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="outbreaks")
    number = models.PositiveIntegerField()
    name = models.CharField(_("Name"), max_length=100)
    # Where it starts, as a mark (world/marks.py): a person, business, place
    # or district. Lost: it is no longer there, another has to be chosen.
    kind = models.CharField(max_length=10, choices=MarkKind.choices)
    key = models.CharField(max_length=120)
    label = models.CharField(max_length=200)
    trace = models.CharField(max_length=300, blank=True)
    lost = models.BooleanField(default=False)
    seed = models.PositiveIntegerField(default=generate_seed)
    # The disease's numbers as they were when it was chosen
    # (DiseaseNumbers.numbers, "choice": where they come from).
    disease = models.JSONField(default=dict)
    # A cult's faith: {"deity": slug or "", "deity_name", "cause", "alignment"}.
    cult = models.JSONField(default=dict, blank=True)
    # As simulate() of engine/plague.py or engine/cult.py takes them.
    settings = models.JSONField(default=dict)
    # The outcome as compressed JSON (world/outbreaks.py); empty: not worked
    # out yet, or the people are no longer the same.
    result = models.BinaryField(null=True, blank=True)
    # The day that was made real, how many it concerned and what it changed:
    # {"day", "count", "people", "offices", "businesses"}; empty: none.
    applied = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["settlement", "number"], name="unique_outbreak_number")]

    def __str__(self):
        return f"{self.settlement}: {self.name}"


class MapMarker(models.Model):
    """Something the owner put on the town map themselves. The place is in
    the map's own units, y upwards; map_fingerprint says which map it was
    placed on (world/map_symbols.py)."""

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="map_markers")
    name = models.CharField(_("Name"), max_length=100)
    symbol = models.CharField(_("Symbol"), max_length=20, choices=symbol_choices, default="pin")
    text = models.TextField(_("Description"), max_length=5000, blank=True)
    x = models.FloatField()
    y = models.FloatField()
    map_fingerprint = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self):
        return f"{self.settlement}: {self.name}"


class SavedEntry(models.Model):
    """A person or business kept under the user's account (world/library.py),
    as the file its export would give, free of the settlement it came from."""

    class Kind(models.TextChoices):
        PERSON = "person", _("Person")
        BUSINESS = "business", _("Business")

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_entries")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=200)
    detail = models.CharField(max_length=300, blank=True)  # a person's race, class and profession
    people = models.PositiveIntegerField(default=1)  # owner and staff of a business
    origin = models.CharField(max_length=100, blank=True)  # the settlement's name
    data = models.BinaryField()
    digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now)
    # Whom or what it was saved from, kept up to date like a bookmark
    # (world/marks.py), so that their page knows it is saved.
    settlement = models.ForeignKey(Settlement, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="saved_entries")
    key = models.CharField(max_length=120, blank=True)
    label = models.CharField(max_length=200, blank=True)
    trace = models.CharField(max_length=300, blank=True)
    lost = models.BooleanField(default=False)

    class Meta:
        ordering = ["kind", "name", "-created_at"]
        verbose_name_plural = "saved entries"

    def __str__(self):
        return self.name

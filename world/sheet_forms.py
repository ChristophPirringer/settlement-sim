"""Forms of the character sheet and the business editor (world/sheet.py)."""
from django import forms
from django.utils.translation import gettext_lazy as _

from rules.models import (
    CharacterClass, ClassType, Deity, Domain, Feat, Item, ItemCategory, PersonalItem, PersonalityType, Profession,
    Race, Spell,
)

from .models import Business, District, Office, Person, Relationship, Street, Vacancy

# How a feat was gained; "manual" for feats added on the sheet.
FEAT_SOURCE_CHOICES = [
    ("level", _("general feat")), ("race", _("racial bonus feat")),
    ("class", _("granted by the class")), ("class bonus", _("class bonus feat")),
    ("combat style", _("combat style")), ("fighter bonus", _("fighter bonus feat")),
    ("wizard bonus", _("wizard bonus feat")), ("manual", _("added by hand")),
]


class PersonForm(forms.ModelForm):
    class Meta:
        model = Person
        fields = [
            "given_name", "family_name", "sex", "age", "race", "character_class", "level",
            "alignment", "personality", "deity", "profession", "workplace", "marital_status", "hit_points",
            "wealth_gp",
            "str_score", "dex_score", "con_score", "int_score", "wis_score", "cha_score",
        ]

    languages = forms.CharField(label=_("Languages"), required=False, max_length=500,
                                help_text=_("Separated by commas."))
    class_path = forms.CharField(
        label=_("Class levels"), required=False, max_length=300,
        help_text=_('For more than one class: the levels in the order taken, e.g. "Fighter 1, '
                    'Wizard 5, Eldritch Knight 2". It sets the class and level above. Empty: '
                    'the class and level above only.'))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        person = self.instance
        # Active rules entries, plus the one the person has now (even if inactive).
        for name, model in (("race", Race), ("character_class", CharacterClass),
                            ("deity", Deity), ("profession", Profession), ("personality", PersonalityType)):
            current = getattr(person, f"{name}_id", None)
            self.fields[name].queryset = model.objects.filter(
                is_active=True) | model.objects.filter(pk=current)
        # The starting class is a base class; prestige classes come later on
        # the class path.
        self.fields["character_class"].queryset = self.fields["character_class"].queryset.exclude(
            class_type=ClassType.PRESTIGE)
        self.fields["workplace"].queryset = Business.objects.filter(
            settlement=person.settlement).select_related("business_type", "deity")
        self.fields["level"].min_value = 1
        self.fields["level"].widget.attrs["min"] = 1
        self.fields["languages"].initial = ", ".join(person.languages or ())
        if person.pk and person.is_multiclass:
            self.fields["class_path"].initial = ", ".join(
                f"{name} {levels}" for name, levels in person.class_path_named)

    def clean_class_path(self):
        """"Fighter 1, Wizard 5" -> [{"class": "fighter", "levels": 1}, ...] (or [])."""
        text = self.cleaned_data["class_path"].strip()
        if not text:
            return []
        classes = {}
        for cls in CharacterClass.objects.all():
            classes[cls.slug] = classes[cls.name.lower()] = cls
        path = []
        for part in [p.strip() for p in text.split(",") if p.strip()]:
            name, _space, levels = part.rpartition(" ")
            cls = classes.get(name.strip().lower()) or classes.get(name.strip().lower().replace(" ", "-"))
            if cls is None or not levels.isdigit() or int(levels) < 1:
                raise forms.ValidationError(
                    _("%(part)s: give a class and its levels, e.g. \"Rogue 2\".") % {"part": part})
            if path and path[-1]["class"] == cls.slug:
                path[-1]["levels"] += int(levels)
            else:
                path.append({"class": cls.slug, "levels": int(levels)})
        if classes[path[0]["class"]].class_type == ClassType.PRESTIGE:
            raise forms.ValidationError(_("The first class must be a base class."))
        if sum(step["levels"] for step in path) > 40:
            raise forms.ValidationError(_("At most 40 levels in all."))
        return path

    def clean(self):
        data = super().clean()
        path = data.get("class_path")
        if path:
            # The path decides the starting class and the character level.
            data["character_class"] = CharacterClass.objects.get(slug=path[0]["class"])
            data["level"] = sum(step["levels"] for step in path)
        return data

    def clean_languages(self):
        return [part.strip() for part in self.cleaned_data["languages"].split(",") if part.strip()]

    def save(self, commit=True):
        self.instance.languages = self.cleaned_data["languages"]
        path = self.cleaned_data.get("class_path") or []
        self.instance.class_levels = path if len(path) > 1 else []
        if path:
            self.instance.character_class = self.cleaned_data["character_class"]
            self.instance.level = self.cleaned_data["level"]
        return super().save(commit)


class SkillRow(forms.Form):
    name = forms.CharField(label=_("Skill"), max_length=60)
    ranks = forms.DecimalField(label=_("Ranks"), min_value=0, max_digits=4, decimal_places=1)


class FeatRow(forms.Form):
    feat = forms.ChoiceField(label=_("Feat"))
    choice = forms.CharField(label=_("Choice"), required=False, max_length=60,
                             help_text=_("Weapon, skill or school, for feats that need one."))
    source = forms.ChoiceField(label=_("From"), choices=FEAT_SOURCE_CHOICES, initial="manual")
    level = forms.IntegerField(label=_("At level"), required=False, min_value=1,
                               help_text=_("The character level the feat was gained at."))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["feat"].choices = [("", "—")] + list(
            Feat.objects.filter(is_active=True).values_list("slug", "name"))


class EquipmentRow(forms.Form):
    item = forms.ChoiceField(label=_("Item"))
    count = forms.IntegerField(label=_("Count"), min_value=1, initial=1)
    masterwork = forms.BooleanField(label=_("Masterwork"), required=False,
                                    help_text=_("Weapons, armor and shields only."))
    enhancement = forms.IntegerField(label=_("Enhancement"), required=False, min_value=0, max_value=5,
                                     help_text=_("+1 to +5, weapons, armor and shields only."))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        groups = {}
        for slug, name, category in Item.objects.filter(is_active=True).values_list(
                "slug", "name", "category"):
            groups.setdefault(ItemCategory(category).label, []).append((slug, name))
        self.fields["item"].choices = [("", "—")] + [
            (label, groups[label]) for label in [c.label for c in ItemCategory] if label in groups]


class PersonalRow(forms.Form):
    item = forms.ChoiceField(label=_("Personal item"))
    detail = forms.CharField(label=_("Detail"), required=False, max_length=200)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["item"].choices = [("", "—")] + list(
            PersonalItem.objects.filter(is_active=True).values_list("slug", "name"))


class RelationshipRow(forms.Form):
    number = forms.IntegerField(label=_("Person number"), min_value=1,
                                help_text=_("The number of the other inhabitant (#12)."))
    category = forms.ChoiceField(label=_("Sees them as"), choices=Relationship.Category.choices)


SkillFormSet = forms.formset_factory(SkillRow, extra=3, can_delete=True)
FeatFormSet = forms.formset_factory(FeatRow, extra=2, can_delete=True)
EquipmentFormSet = forms.formset_factory(EquipmentRow, extra=3, can_delete=True)
PersonalFormSet = forms.formset_factory(PersonalRow, extra=1, can_delete=True)
RelationshipFormSet = forms.formset_factory(RelationshipRow, extra=2, can_delete=True)


class MagicForm(forms.Form):
    """Spells known or spellbook, and domains, of a spellcaster."""

    spells = forms.MultipleChoiceField(
        label=_("Spells"), required=False,
        widget=forms.SelectMultiple(attrs={"size": 16}),
        help_text=_("Hold Ctrl (or Cmd) to choose several."))
    domains = forms.MultipleChoiceField(
        label=_("Domains"), required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, magic=None, domain_count=0, **kwargs):
        super().__init__(*args, **kwargs)
        magic = magic or {}
        list_name = magic.get("list")
        self.levels = {}
        choices = []
        if magic.get("style") in ("spontaneous", "spellbook"):
            spells = sorted(
                Spell.objects.filter(is_active=True, class_levels__has_key=list_name),
                key=lambda spell: (spell.class_levels[list_name], spell.name))
            for spell in spells:
                level = spell.class_levels[list_name]
                self.levels[spell.slug] = level
                choices.append((spell.slug, f"{level}: {spell.name}"))
            book = magic.get("known") or magic.get("spellbook") or {}
            self.fields["spells"].initial = [slug for slugs in book.values() for slug in slugs]
        else:
            del self.fields["spells"]
        if "spells" in self.fields:
            self.fields["spells"].choices = choices
        if domain_count:
            self.fields["domains"].choices = list(
                Domain.objects.filter(is_active=True).exclude(granted_power="")
                .values_list("slug", "name"))
            self.fields["domains"].initial = magic.get("domains") or []
        else:
            del self.fields["domains"]

    def by_level(self):
        """The chosen spells as {"level": [slugs]}, as stored."""
        book = {}
        for slug in self.cleaned_data.get("spells", ()):
            book.setdefault(str(self.levels[slug]), []).append(slug)
        return {level: sorted(slugs) for level, slugs in sorted(book.items(), key=lambda i: int(i[0]))}


class PersonChoice(forms.ModelChoiceField):
    def label_from_instance(self, person):
        job = f" ({person.profession.name})" if person.profession_id else ""
        return f"#{person.number} {person.full_name}{job}"


class PeopleChoice(forms.ModelMultipleChoiceField):
    def label_from_instance(self, person):
        return PersonChoice.label_from_instance(None, person)


class BusinessForm(forms.ModelForm):
    owner = PersonChoice(label=_("Owner"), queryset=Person.objects.none(), required=False)
    staff = PeopleChoice(
        label=_("Staff"), queryset=Person.objects.none(), required=False,
        widget=forms.SelectMultiple(attrs={"size": 12}),
        help_text=_("The people who work here. Someone added here leaves their old workplace."))

    class Meta:
        model = Business
        fields = ["name", "business_type", "owner", "deity", "fortune", "standing", "district", "street"]
        labels = {"district": _("District"), "street": _("Street")}
        help_texts = {"street": _("A street of its trade in that district, or none: elsewhere in the district.")}

    def clean_fortune(self):
        value = self.cleaned_data.get("fortune")
        return self.instance.fortune if value in (None, "") else value

    def clean_standing(self):
        value = self.cleaned_data.get("standing")
        return self.instance.standing if value in (None, "") else value

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = Person.objects.filter(
            settlement=self.instance.settlement).select_related("profession").order_by("index")
        self.fields["owner"].queryset = people
        # Left out of a form: the fortune stays as it is.
        self.fields["fortune"].required = False
        self.fields["standing"].required = False
        self.fields["staff"].queryset = people
        self.fields["staff"].initial = list(self.instance.staff.values_list("pk", flat=True))
        self.fields["deity"].queryset = Deity.objects.filter(is_active=True) | Deity.objects.filter(
            pk=self.instance.deity_id)
        districts = self.instance.settlement.districts.select_related("district_type")
        # Left out of a form: the place stays as it is.
        if districts.exists() and not (self.is_bound and "district" not in self.data):
            self.fields["district"].queryset = districts
            self.fields["district"].label_from_instance = lambda d: f"{d.name} ({d.district_type.name})"
            self.fields["street"].queryset = Street.objects.filter(
                district__settlement=self.instance.settlement).select_related("district", "business_type")
            self.fields["street"].label_from_instance = (
                lambda s: f"{s.name} ({s.business_type.name}, {s.district.name})")
        else:
            del self.fields["district"], self.fields["street"]

    def clean(self):
        cleaned = super().clean()
        street = cleaned.get("street")
        if street:
            if street.district_id != getattr(cleaned.get("district"), "pk", None):
                self.add_error("street", _("This street lies in another district."))
            elif street.business_type_id != getattr(cleaned.get("business_type"), "pk", None):
                self.add_error("street", _("This street is for another trade."))
        return cleaned


class OfficeForm(forms.ModelForm):
    """One seat of a settlement role: who holds it, or why it is vacant."""

    class Meta:
        model = Office
        fields = ["holder", "vacancy"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["holder"].queryset = Person.objects.filter(
            settlement=self.instance.settlement).select_related("profession").order_by("index")
        self.fields["holder"].label_from_instance = lambda p: f"#{p.number} {p.full_name}" + (
            f" ({p.profession.name})" if p.profession else "")
        self.fields["holder"].help_text = _("Empty: the seat is vacant.")

    def clean(self):
        data = super().clean()
        if data.get("holder"):
            data["vacancy"] = ""
        elif not data.get("vacancy"):
            data["vacancy"] = Vacancy.UNFILLED
        if data.get("vacancy") != Vacancy.DIED:
            self.instance.predecessor = None
        return data


class DistrictForm(forms.Form):
    """A district's name and the names of its streets (one field each,
    "street-<pk>"). Names stay unique within the settlement."""
    name = forms.CharField(label=_("Name"), max_length=120)

    def __init__(self, *args, district, **kwargs):
        super().__init__(*args, **kwargs)
        self.district = district
        self.fields["name"].initial = district.name
        self.streets = list(district.streets.select_related("business_type").order_by("-count", "name"))
        for street in self.streets:
            self.fields[f"street-{street.pk}"] = forms.CharField(
                label=street.business_type.name, max_length=120, initial=street.name, required=False)

    def street_fields(self):
        return [(street, self[f"street-{street.pk}"]) for street in self.streets]

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if self.district.settlement.districts.exclude(pk=self.district.pk).filter(name=name).exists():
            raise forms.ValidationError(_("Another district already has this name."))
        return name

    def clean(self):
        cleaned = super().clean()
        mine = {street.pk for street in self.streets}
        taken = set(Street.objects.filter(district__settlement=self.district.settlement)
                    .exclude(pk__in=mine).values_list("name", flat=True))
        seen = set()
        for street in self.streets:
            key = f"street-{street.pk}"
            name = (cleaned.get(key) or "").strip() or street.name  # empty: as it was
            if name in taken or name in seen:
                self.add_error(key, _("Another street already has this name."))
            seen.add(name)
            cleaned[key] = name
        return cleaned


class MoveHouseholdForm(forms.Form):
    district = forms.ModelChoiceField(label=_("Move the household to"), queryset=District.objects.none())

    def __init__(self, *args, settlement, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["district"].queryset = settlement.districts.select_related("district_type")
        self.fields["district"].label_from_instance = lambda d: f"{d.name} ({d.district_type.name})"

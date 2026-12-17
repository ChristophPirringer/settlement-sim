import re
import unicodedata

from django import forms
from django.utils.translation import gettext_lazy as _

from engine.districts import LAYOUT_OPTIONS
from engine.parameters import MAX_VALUE, MAX_POPULATION, MIN_POPULATION, PARAMETERS, TAG_GROUPS, TEMPERATE
from rules.models import Race, Resource, ResourceCategory
from .models import MAX_SEED, MapMarker, Note, Settlement


class RangeInput(forms.NumberInput):
    """Renders <input type="range">: a slider instead of a number box."""

    input_type = "range"


# The layout choices on the settlement form: (label, help, {value: label});
# "" is "decide for me" (engine/districts.py LAYOUT_OPTIONS).
LAYOUT_FIELDS = {
    "walls": (_("Town walls"), _("Decided by size, conditions and militarization unless you choose."),
              {"walled": _("Walled"), "open": _("No walls")}),
    "castle": (_("Castle"), _("A castle or citadel district."),
               {"yes": _("Always a castle"), "no": _("No castle")}),
    "outside": (_("Districts outside the walls"), _("Only for walled towns."),
                {"none": _("None"), "many": _("Many (a shanty town)")}),
    "gates": (_("Gates and roads"), _("How many gates and main roads lead into the town."),
              {"few": _("Few"), "many": _("Many (a crossroads town)")}),
}


class SettlementForm(forms.ModelForm):
    class Meta:
        model = Settlement
        # An explicit list: only these fields can ever be set from a form.
        # "owner" is deliberately absent; the server sets it.
        fields = ["name", "population", "seed", "dominant_races", "chosen_resources", "resources_only", "criminal_groups"]
        labels = {
            "name": _("Name"),
            "population": _("Population"),
            "seed": _("Seed"),
            "dominant_races": _("Dominant race(s)"),
            "chosen_resources": _("Local resources"),
            "resources_only": _("Only these resources"),
            "criminal_groups": _("Criminal organizations"),
        }
        help_texts = {
            "population": _("Between %(low)s and %(high)s inhabitants.") % {
                "low": MIN_POPULATION, "high": MAX_POPULATION,
            },
            "seed": _("The same inputs and the same seed always give the same "
                      "settlement. Keep the suggested number or enter your own."),
            "dominant_races": _("Choose one or more. Together they make up the share "
                                "set by the homogeneity slider; several split it equally."),
            "chosen_resources": _("Optional. Resources ticked here are always local. The others are "
                                  "drawn by size, terrain and climate. Greyed ones do not fit the "
                                  "terrain and climate chosen above, but can still be picked."),
            "resources_only": _("Draw no other resources than the ones ticked."),
            "criminal_groups": _("From a small city up: thieves' guilds, assassins and smugglers form organizations "
                                 "with bosses and members among the inhabitants."),
        }
        widgets = {"dominant_races": forms.CheckboxSelectMultiple,
                   "chosen_resources": forms.CheckboxSelectMultiple}
        error_messages = {
            "dominant_races": {"required": _("Choose at least one dominant race.")},
        }

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        # The owner always comes from the logged-in user, never from the form.
        self.instance.owner = owner
        self.owner = owner

        # One slider per parameter. Their names come from engine/parameters.py,
        # so a new slider appears here automatically.
        current = self.instance.chosen_parameters
        for name, label in PARAMETERS.items():
            self.fields[f"param_{name}"] = forms.IntegerField(
                label=label,
                min_value=0,
                max_value=MAX_VALUE,
                initial=current[name],
                widget=RangeInput,
            )

        # The layout: each choice from LAYOUT_FIELDS or "decide for me".
        options = self.instance.layout_options or {}
        for key, (label, help_text, values) in LAYOUT_FIELDS.items():
            assert set(values) == set(LAYOUT_OPTIONS[key])
            self.fields[f"layout_{key}"] = forms.ChoiceField(
                label=label, help_text=help_text, required=False, initial=options.get(key, ""),
                choices=[("", _("Decide for me"))] + list(values.items()),
            )

        # The tags in their groups: climate one choice, the others checkboxes.
        # The server only accepts values from TAG_GROUPS, so a tampered
        # request with an unknown tag is rejected as an invalid choice.
        chosen = set(self.instance.tags or [])
        for key, (label, tags) in TAG_GROUPS.items():
            choices = list(tags.items())
            if key == "climate":
                initial = next((tag for tag in tags if tag in chosen), TEMPERATE)
                field = forms.ChoiceField(
                    choices=choices, widget=forms.RadioSelect, initial=initial, required=False,
                )
            else:
                field = forms.MultipleChoiceField(
                    choices=choices, widget=forms.CheckboxSelectMultiple, required=False,
                    initial=[tag for tag in tags if tag in chosen],
                )
            field.label = _(label)
            self.fields[f"tags_{key}"] = field

        # Only active resources can be chosen; a tampered id is an invalid choice.
        self.fields["chosen_resources"].queryset = Resource.objects.filter(is_active=True)

        # Only active races can be chosen. Anything else, such as a tampered
        # id, is rejected as an invalid choice.
        races = self.fields["dominant_races"]
        races.queryset = Race.objects.filter(is_active=True)
        races.required = True  # optional on the model, required in the form
        # Pre-tick Human for a new settlement. For an existing one, the saved
        # choice takes priority over this initial value.
        races.initial = list(
            Race.objects.filter(slug="human", is_active=True).values_list("pk", flat=True)
        )

    def sliders(self):
        """The slider fields in order, for the template to loop over."""
        return [self[f"param_{name}"] for name in PARAMETERS]

    def layout_fields(self):
        return [self[f"layout_{key}"] for key in LAYOUT_FIELDS]

    def tag_fields(self):
        """The tag group fields in order, for the template to loop over."""
        return [self[f"tags_{key}"] for key in TAG_GROUPS]

    def resource_groups(self):
        """The resource checkboxes by category, for the template: [(label,
        [(resource, checked)])]. Each resource carries its terrains and
        climates for the script that greys out unsuitable ones."""
        field = self["chosen_resources"]
        chosen = {str(value) for value in (field.value() or [])}
        by_category = {}
        for resource in self.fields["chosen_resources"].queryset:
            by_category.setdefault(resource.category, []).append((resource, str(resource.pk) in chosen))
        return [(label, by_category[value]) for value, label in ResourceCategory.choices
                if value in by_category]

    def clean_name(self):
        """Django calls clean_<field>() after the field's own checks."""
        # NFC makes visually identical text byte-identical ("é" typed as
        # one character or as e + accent).
        name = unicodedata.normalize("NFC", self.cleaned_data["name"])
        # Collapse any run of spaces, tabs or line breaks into a single space.
        name = re.sub(r"\s+", " ", name).strip()

        # Whitespace is already normalized, so any control character left
        # is an invisible oddity we do not want in a name.
        if any(unicodedata.category(ch).startswith("C") for ch in name):
            raise forms.ValidationError(_("The name contains invalid characters."))
        if not any(ch.isalpha() for ch in name):
            raise forms.ValidationError(_("The name must contain at least one letter."))

        # Duplicate check: ignores capitalization, scoped to this owner's own
        # settlements, and ignores the settlement being edited.
        duplicates = Settlement.objects.filter(owner=self.owner, name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError(_("You already have a settlement with this name."))
        return name

    def clean_seed(self):
        seed = self.cleaned_data["seed"]
        if seed > MAX_SEED:
            raise forms.ValidationError(
                _("The seed must be at most %(max)s.") % {"max": MAX_SEED}
            )
        return seed

    def clean(self):
        """Runs after all single-field checks, and before the model checks itself."""
        cleaned = super().clean()
        # Gather the sliders into the model's JSON field now, so the model's
        # own validation (Settlement.clean) sees them.
        self.instance.parameters = {
            name: cleaned[f"param_{name}"]
            for name in PARAMETERS
            if f"param_{name}" in cleaned
        }
        tags = []
        for key in TAG_GROUPS:
            value = cleaned.get(f"tags_{key}")
            if value:
                tags.extend([value] if isinstance(value, str) else value)
        self.instance.tags = tags
        self.instance.layout_options = {key: cleaned[f"layout_{key}"] for key in LAYOUT_FIELDS
                                        if cleaned.get(f"layout_{key}")}
        return cleaned


class ImportForm(forms.Form):
    """An uploaded export: people.csv, or a ZIP with businesses or a settlement."""

    file = forms.FileField(
        label=_("File"),
        help_text=_("A people CSV file, or a ZIP file exported here (businesses or a settlement)."),
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,.zip"}),
    )


class NoteText(forms.Textarea):
    """Browsers send line ends as \\r\\n; stored, and counted, as one."""

    def value_from_datadict(self, data, files, name):
        value = super().value_from_datadict(data, files, name)
        return value.replace("\r\n", "\n") if value else value


class NoteForm(forms.ModelForm):
    """A note's text and the day and time it was written."""

    class Meta:
        model = Note
        fields = ["text", "created_at"]
        widgets = {"text": NoteText(attrs={"rows": 8}),
                   "created_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}


class MarkerForm(forms.ModelForm):
    """A marker on the town map (world/marker_views.py)."""

    class Meta:
        model = MapMarker
        fields = ["name", "symbol", "text", "x", "y"]
        widgets = {"text": NoteText}

    def __init__(self, *args, radius, **kwargs):
        super().__init__(*args, **kwargs)
        self.radius = radius

    def clean(self):
        data = super().clean()
        x, y = data.get("x"), data.get("y")
        if x is not None and y is not None and x * x + y * y > self.radius ** 2:
            raise forms.ValidationError(_("This spot is not on the map."))
        return data


class ArmsForm(forms.Form):
    """The coat of arms edited by hand (engine/heraldry.py): every field a
    choice from a fixed list."""

    def __init__(self, *args, deities=(), **kwargs):
        from engine import heraldry as h
        from engine import heraldry_ornaments as ornaments
        from . import heraldry as words

        super().__init__(*args, **kwargs)

        def pick(name, values, labels, label, required=False):
            choices = [(str(value), labels[value]) for value in values]
            self.fields[name] = forms.ChoiceField(label=label, choices=choices, required=required)

        tinctures = list(h.TINCTURES)
        plain = [t for t in tinctures if t != "ermine"]
        none = {"": _("None"), **words.TINCTURE_LABELS}
        variants = {v: str(v + 1) for v in range(h.VARIANTS)}
        pick("shape", h.SHAPES, words.SHAPE_LABELS, _("Shape"), True)
        pick("division", h.DIVISIONS, words.DIVISION_LABELS, _("Field"), True)
        pick("line", h.LINES, words.LINE_LABELS, _("Dividing line"), True)
        pick("field", tinctures, words.TINCTURE_LABELS, _("Colour of the field"), True)
        pick("field2", tinctures, words.TINCTURE_LABELS, _("Second colour of the field"), True)
        pick("ordinary", h.ORDINARIES, words.ORDINARY_LABELS, _("Band"))
        pick("ordinary_tincture", tinctures, words.TINCTURE_LABELS, _("Colour of the band"), True)
        pick("charge", h.CHARGES, words.CHARGE_LABELS, _("Main figure"), True)
        pick("variant", range(h.VARIANTS), variants, _("Drawing"), True)
        pick("tincture", plain, words.TINCTURE_LABELS, _("Colour of the figures"), True)
        pick("count", (1, 2, 3), {1: "1", 2: "2", 3: "3"}, _("How many (on a plain field)"), True)
        pick("second", h.CHARGES, words.CHARGE_LABELS, _("Second figure"), True)
        pick("second_variant", range(h.VARIANTS), variants, _("Drawing"), True)
        pick("chief", [""] + tinctures, none, _("Band at the top"))
        pick("chief_count", (0, 1, 2, 3), {0: "0", 1: "1", 2: "2", 3: "3"}, _("Figures on it"), True)
        pick("bordure", [""] + tinctures, none, _("Border"))
        self.fields["roundels"] = forms.BooleanField(label=_("Coins on the border"), required=False)
        pick("canton", [""] + tinctures, none, _("Square in the top corner"))
        pick("escutcheon", [""] + tinctures, none, _("Small shield in the middle"))
        pick("holy", h.HOLY_PLACES, words.HOLY_LABELS, _("Holy symbol"))
        self.fields["deity"] = forms.ChoiceField(label=_("Of the god"), required=False,
                                                 choices=[("", _("None"))] + list(deities))
        self.fields["diaper"] = forms.BooleanField(label=_("Patterned background"), required=False)
        pick("crown", h.CROWNS, words.CROWN_LABELS, _("Wall crown"), True)
        self.fields["crown_gold"] = forms.BooleanField(label=_("Gold crown"), required=False)
        pick("branches", h.BRANCHES, words.BRANCH_LABELS, _("Branches"))
        pick("behind", h.BEHIND, words.BEHIND_LABELS, _("Behind the shield"))
        pick("helmet", ornaments.HELMETS, words.HELMET_LABELS, _("Helmet (instead of a crown)"))
        self.fields["mantling"] = forms.BooleanField(label=_("Mantling from the helmet"), required=False)
        pick("crest", ornaments.CRESTS, words.CREST_LABELS, _("Crest on the helmet"))
        pick("supporters", ornaments.SUPPORTERS, words.SUPPORTER_LABELS, _("Holding the shield (instead of branches)"))

    GROUPS = (("shape", "division", "line", "field", "field2", "diaper"),
              ("charge", "variant", "tincture", "count", "second", "second_variant"),
              ("ordinary", "ordinary_tincture", "chief", "chief_count", "bordure", "roundels", "canton", "escutcheon"),
              ("holy", "deity"),
              ("crown", "crown_gold", "branches", "behind"),
              ("helmet", "mantling", "crest", "supporters"))

    @property
    def field_groups(self):
        """The fields in the editor's groups (GROUPS)."""
        return [[self[name] for name in group] for group in self.GROUPS]

    def arms(self):
        """The cleaned values as a design (engine/heraldry.py)."""
        from engine.heraldry import clean

        data = dict(self.cleaned_data)
        for key in ("variant", "count", "second_variant", "chief_count", "crown"):
            data[key] = int(data[key])
        return clean(data)


def arms_initial(arms):
    """A design as the form's starting values."""
    return {key: (value if isinstance(value, bool) else str(value)) for key, value in arms.items()}

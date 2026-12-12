import re
import unicodedata

from django import forms
from django.utils.translation import gettext_lazy as _

from engine.parameters import MAX_VALUE, MAX_POPULATION, MIN_POPULATION, PARAMETERS, TAGS
from rules.models import Race
from .models import MAX_SEED, Settlement


class RangeInput(forms.NumberInput):
    """Renders <input type="range">: a slider instead of a number box."""

    input_type = "range"


class SettlementForm(forms.ModelForm):
    # Checkboxes. The server only accepts values from TAGS, so a tampered
    # request with an unknown tag is rejected as an invalid choice.
    tags = forms.MultipleChoiceField(
        label=_("Terrain and conditions"),
        choices=list(TAGS.items()),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = Settlement
        # An explicit list: only these fields can ever be set from a form.
        # "owner" is deliberately absent; the server sets it.
        fields = ["name", "population", "seed", "dominant_races", "tags"]
        labels = {
            "name": _("Name"),
            "population": _("Population"),
            "seed": _("Seed"),
            "dominant_races": _("Dominant race(s)"),
        }
        help_texts = {
            "population": _("Between %(low)s and %(high)s inhabitants.") % {
                "low": MIN_POPULATION, "high": MAX_POPULATION,
            },
            "seed": _("The same inputs and the same seed always give the same "
                      "settlement. Keep the suggested number or enter your own."),
            "dominant_races": _("Choose one or more. Together they make up the share "
                                "set by the homogeneity slider; several split it equally."),
        }
        widgets = {"dominant_races": forms.CheckboxSelectMultiple}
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
        current = self.instance.effective_parameters
        for name, label in PARAMETERS.items():
            self.fields[f"param_{name}"] = forms.IntegerField(
                label=label,
                min_value=0,
                max_value=MAX_VALUE,
                initial=current[name],
                widget=RangeInput,
            )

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
        return cleaned

class ImportForm(forms.Form):
    """An uploaded export: people.csv, or a ZIP with businesses or a settlement."""

    file = forms.FileField(
        label=_("File"),
        help_text=_("A people CSV file, or a ZIP file exported here (businesses or a settlement)."),
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,.zip"}),
    )

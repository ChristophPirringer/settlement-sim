"""The rules editor: forms for every kind of rules entry (superadmin only).

One registry (KINDS) drives the generic editor pages in editor_views.py:
each kind has its model, a page to show an entry (if the catalog has one)
and, for classes, deities and business types, its weight rules.
"""
import json

from django import forms
from django.db import models
from django.forms.models import inlineformset_factory, modelform_factory
from django.utils.html import strip_tags
from django.utils.text import Truncator
from django.utils.translation import gettext_lazy as _

from engine.effects import describe_effect

from .editor_help import example_for, help_for

from .map_symbols import symbol_choices
from .models import (
    BusinessType,
    BusinessWeightRule,
    CharacterClass,
    ClassWeightRule,
    Deity,
    DeityWeightRule,
    Domain,
    Feat,
    Item,
    Disease,
    Familiar,
    Guild,
    PersonalityType,
    PersonalItem,
    Resource,
    DistrictType,
    DistrictTypeWeightRule,
    Profession,
    Race,
    RacialTrait,
    Role,
    Source,
    Spell,
)


class Kind:
    def __init__(self, key, model, label, detail_url=None, rules=None):
        self.key = key
        self.model = model
        self.label = label
        self.detail_url = detail_url  # catalog page name, takes the slug
        self.rules = rules  # (rule model, link field name) or None


KINDS = {kind.key: kind for kind in [
    Kind("classes", CharacterClass, _("Classes"), "rules:class_detail",
         (ClassWeightRule, "character_class")),
    Kind("feats", Feat, _("Feats"), "rules:feat_detail"),
    Kind("spells", Spell, _("Spells"), "rules:spell_detail"),
    Kind("domains", Domain, _("Domains"), "rules:domain_detail"),
    Kind("items", Item, _("Equipment"), "rules:item_detail"),
    Kind("personal-items", PersonalItem, _("Personal items")),
    Kind("resources", Resource, _("Resources"), "rules:resource_detail"),
    Kind("district-types", DistrictType, _("District types"), "rules:district_type_detail",
         (DistrictTypeWeightRule, "district_type")),
    Kind("guilds", Guild, _("Guilds")),
    Kind("familiars", Familiar, _("Familiars")),
    Kind("personalities", PersonalityType, _("Personality types")),
    Kind("diseases", Disease, _("Diseases")),
    Kind("deities", Deity, _("Deities"), "rules:deity_detail", (DeityWeightRule, "deity")),
    Kind("races", Race, _("Races"), "rules:race_detail"),
    Kind("traits", RacialTrait, _("Racial traits")),
    Kind("professions", Profession, _("Professions")),
    Kind("roles", Role, _("Settlement roles"), "rules:role_detail"),
    Kind("businesses", BusinessType, _("Business types"), "rules:business_detail",
         (BusinessWeightRule, "business_type")),
    Kind("sources", Source, _("Sources")),
]}


def kind_of(entry):
    """The editor kind of an entry, or None."""
    for kind in KINDS.values():
        if isinstance(entry, kind.model):
            return kind
    return None


class PrettyJSONField(forms.JSONField):
    """JSON shown indented, so lists and tables can be read and edited."""

    def prepare_value(self, value):
        if isinstance(value, forms.fields.InvalidJSONInput):
            return value
        return json.dumps(value, ensure_ascii=False, indent=2, cls=self.encoder)


def _formfield(field, **kwargs):
    """How each model field is edited: JSON indented in a large box, long
    texts in a large box, the rest as Django does it."""
    if isinstance(field, models.JSONField):
        return field.formfield(form_class=PrettyJSONField, widget=forms.Textarea(
            attrs={"rows": 12, "class": "code", "spellcheck": "false"}), **kwargs)
    if isinstance(field, models.TextField):
        return field.formfield(widget=forms.Textarea(attrs={"rows": 8}), **kwargs)
    return field.formfield(**kwargs)


class Checklist(forms.CheckboxSelectMultiple):
    """Links to other entries (a race's traits, a deity's domains, a business
    type's professions) as a filterable list of checkboxes, each with a line
    on what the entry is or does; the ticked ones first."""

    template_name = "rules/editor/widgets/checklist.html"

    def __init__(self, *args, describe=None, add_kind=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.describe = describe or (lambda entry: "")
        self.add_kind = add_kind

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        chosen = {str(v) for v in (value or ())}
        entries = {str(entry.pk): entry for entry in self.choices.queryset}
        options = []
        for group in context["widget"]["optgroups"]:
            for option in group[1]:
                entry = entries.get(str(option["value"]))
                option["description"] = self.describe(entry) if entry else ""
                option["edit_kind"] = self.add_kind
                option["pk"] = entry.pk if entry else None
                options.append(option)
        options.sort(key=lambda option: str(option["value"]) not in chosen)
        context["widget"]["options"] = options
        context["widget"]["add_kind"] = self.add_kind
        return context


class SymbolPicker(forms.RadioSelect):
    """The map's symbols to choose from, drawn."""

    template_name = "rules/editor/widgets/symbols.html"


class PaletteEditor(forms.Textarea):
    """A race's colours (engine/looks.py palettes) as colour pickers with their
    words (js/palette_editor.js), over the JSON they are stored as."""

    template_name = "rules/editor/widgets/palette.html"

    def __init__(self, race=""):
        super().__init__(attrs={"rows": 12})
        self.race = race

    def get_context(self, name, value, attrs):
        from engine.looks import PALETTE_KEYS, PALETTE_MINIMUM, default_palette

        context = super().get_context(name, value, attrs)
        names = {"skin": _("Skin, from light to dark"), "hair": _("Hair, from light to dark"), "red_hair": _("Red hair"),
                 "light_eyes": _("Light eyes"), "dark_eyes": _("Dark eyes"),
                 "special_eyes": _("Elven or rare eyes (for elves and half-elves the elven ones)"),
                 "special_hair": _("Elven or rare hair (for elves and half-elves the elven ones)")}
        context["widget"]["labels"] = json.dumps({key: {"label": str(names[key]), "minimum": PALETTE_MINIMUM[key]} for key in PALETTE_KEYS})
        context["widget"]["default"] = json.dumps(default_palette(self.race))
        return context


def _short(text, words=18):
    return Truncator(strip_tags(text or "")).words(words)


def _describe_trait(trait):
    effects = "; ".join(describe_effect(effect) for effect in trait.effects or ())
    return effects or _short(trait.description)


def _describe_domain(domain):
    return _short(domain.granted_power)


def _describe_profession(profession):
    skills = ", ".join(profession.skills[:3]) if profession.skills else ""
    return f"{profession.get_category_display()}" + (f" · {skills}" if skills else "")


# Many-to-many fields shown as a checklist: field name -> (describe, kind key of the linked entries).
CHECKLISTS = {
    "traits": (_describe_trait, "traits"),
    "domains": (_describe_domain, "domains"),
    "professions": (_describe_profession, "professions"),
}


class EntryForm(forms.ModelForm):
    """The slug is the entry's address and the key other data refers to: it
    is set once, when the entry is added. Every field gets its explanation
    (rules/editor_help.py)."""

    kind_key = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and "slug" in self.fields:
            self.fields["slug"].disabled = True
            self.fields["slug"].help_text = _("Fixed once the entry exists: other data refers to it.")
        self.formats = {}
        for name, field in self.fields.items():
            model_field = self._meta.model._meta.get_field(name)
            text, rows = help_for(self.kind_key, name, isinstance(model_field, models.TextField))
            if text:
                field.help_text = text
            example = None
            if isinstance(model_field, models.JSONField):
                example = example_for(self._meta.model, name, self.instance if self.instance.pk else None)
            if rows or example:
                self.formats[name] = {"rows": rows, "example": example}
            if name == "palette":
                field.widget = PaletteEditor(self.instance.slug if self.instance.pk else "")
                self.formats.pop(name, None)  # the pickers show the format
            if name == "symbol":
                field.widget = SymbolPicker(choices=[("", _("none")), *symbol_choices()])
            if name in CHECKLISTS and model_field.many_to_many:
                describe, kind = CHECKLISTS[name]
                field.widget = Checklist(describe=describe, add_kind=kind, choices=field.choices)
                field.widget.choices = field.choices

    def fields_with_help(self):
        """(bound field, format help or None) for the template."""
        return [(self[name], self.formats.get(name)) for name in self.fields]


def entry_form(kind):
    return modelform_factory(
        kind.model, form=type("EntryForm", (EntryForm,), {"kind_key": kind.key}),
        exclude=("created_at", "updated_at"), formfield_callback=_formfield,
    )


def rules_formset(kind):
    """The weight rules of a class, deity or business type, as rows."""
    if not kind.rules:
        return None
    rule_model, link = kind.rules
    return inlineformset_factory(
        kind.model, rule_model, fk_name=link, exclude=("created_at", "updated_at"),
        extra=1, can_delete=True,
    )


class SettingsForm(forms.ModelForm):
    """The rules-wide settings; the strength is a slider (0-200%)."""

    class Meta:
        from .models import RulesSettings

        model = RulesSettings
        fields = ["ability_method", "resource_price_strength", "inhabitants_per_district", "street_minimum"]
        labels = {"ability_method": _("How ability scores are generated"),
                  "resource_price_strength": _("Resource price strength (%)"),
                  "inhabitants_per_district": _("Inhabitants per district"),
                  "street_minimum": _("Businesses for a street")}
        widgets = {"ability_method": forms.RadioSelect,
                   "resource_price_strength": forms.NumberInput(
            attrs={"type": "range", "min": 0, "max": 200, "step": 5})}

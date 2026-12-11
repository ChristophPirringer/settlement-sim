"""The rules editor: forms for every kind of rules entry (superadmin only).

One registry (KINDS) drives the generic editor pages in editor_views.py:
each kind has its model, a page to show an entry (if the catalog has one)
and, for classes, deities and business types, its weight rules.
"""
import json

from django import forms
from django.db import models
from django.forms.models import inlineformset_factory, modelform_factory
from django.utils.translation import gettext_lazy as _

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
    Profession,
    Race,
    RacialTrait,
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
    Kind("deities", Deity, _("Deities"), "rules:deity_detail", (DeityWeightRule, "deity")),
    Kind("races", Race, _("Races"), "rules:race_detail"),
    Kind("traits", RacialTrait, _("Racial traits")),
    Kind("professions", Profession, _("Professions")),
    Kind("businesses", BusinessType, _("Business types"), None,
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


class EntryForm(forms.ModelForm):
    """The slug is the entry's address and the key other data refers to: it
    is set once, when the entry is added."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and "slug" in self.fields:
            self.fields["slug"].disabled = True
            self.fields["slug"].help_text = _("Fixed once the entry exists: other data refers to it.")


def entry_form(kind):
    return modelform_factory(
        kind.model, form=EntryForm, exclude=("created_at", "updated_at"),
        formfield_callback=_formfield,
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

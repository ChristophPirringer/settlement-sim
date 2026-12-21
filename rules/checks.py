"""Whether resources, business stock and items still fit together.

The chain local resource -> goods words -> stock entries -> businesses is
held together by plain words and slugs (engine/resources.py, audit). The
rules editor shows the audit on its index page, and saving a resource or a
business type is refused when it would add a new error: a typo in a
business or resource slug, a resource that no longer changes anything, a
draw from items that do not exist. Errors that were there before the edit
do not block it, so an old problem never stops an unrelated change.
"""
from django.core.exceptions import ValidationError

from engine.resources import audit

from .models import BusinessType, Item, Resource, Spell


def _resources():
    return {r.slug: {"name": r.name, "producers": r.producers, "users": r.users, "goods": r.goods}
            for r in Resource.objects.filter(is_active=True)}


def _stock():
    return {b.slug: b.stock or [] for b in BusinessType.objects.filter(is_active=True)}


def _items():
    return {i.slug: {"name": i.name, "category": i.category, "group": i.group}
            for i in Item.objects.filter(is_active=True)}


def rules_audit():
    """The audit of the rules data as it is stored: {"errors", "warnings"}."""
    return audit(_resources(), _stock(), _items())


def _new_errors(resources, stock, items, only_resources, only_businesses):
    """The errors the edited data has in the given part of the chain that
    the stored data does not have."""
    before = set(audit(_resources(), _stock(), items, only_resources, only_businesses)["errors"])
    return [error for error in audit(resources, stock, items, only_resources, only_businesses)["errors"]
            if error not in before]


def check_resource(resource):
    """Raise ValidationError if saving this resource breaks the chain."""
    resources = _resources()
    old = Resource.objects.filter(pk=resource.pk).values_list("slug", flat=True).first() if resource.pk else None
    resources.pop(old, None)
    if resource.is_active:
        resources[resource.slug] = {"name": resource.name, "producers": resource.producers or [],
                                    "users": resource.users or [], "goods": resource.goods or []}
    errors = _new_errors(resources, _stock(), _items(), {resource.slug} | ({old} if old else set()), set())
    if errors:
        raise ValidationError(errors)


def check_business_type(business_type):
    """Raise ValidationError if saving this business type breaks the chain
    (a resource left with nothing sold, an unknown item or resource). Only
    the resources that name it, and its own stock, are checked."""
    stock = _stock()
    old = (BusinessType.objects.filter(pk=business_type.pk).values_list("slug", flat=True).first()
           if business_type.pk else None)
    stock.pop(old, None)
    if business_type.is_active:
        stock[business_type.slug] = business_type.stock or []
    slugs = {business_type.slug} | ({old} if old else set())
    resources = _resources()
    named = {slug for slug, r in resources.items()
             if slugs & (set(r.get("producers") or ()) | set(r.get("users") or ()))}
    errors = _new_errors(resources, stock, _items(), named, slugs)
    spells = {slug for entry in business_type.stock or [] for slug in entry.get("spells") or ()}
    unknown = sorted(spells - set(Spell.objects.filter(slug__in=spells).values_list("slug", flat=True)))
    if unknown:
        errors.append(f"unknown spell(s): {', '.join(unknown)}")
    if errors:
        raise ValidationError({"stock": errors})

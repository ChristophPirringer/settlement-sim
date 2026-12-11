"""Edit, delete and add buttons for the rules editor on the catalog pages.

Only the superadmin sees them (the rules are shared by every user). They
link to the editor pages with ?next= so that saving, deleting or cancelling
comes back to the catalog page.

{% rules_add "races" %}             an "Add" button for a kind of entry
{% rules_actions race "races" %}    edit and delete icons for one entry
"""
from django import template
from django.urls import reverse
from django.utils.http import urlencode

register = template.Library()


def _back(context):
    request = context.get("request")
    return request.get_full_path() if request else ""


def _with_next(url, context):
    back = _back(context)
    return f"{url}?{urlencode({'next': back})}" if back else url


@register.inclusion_tag("rules/editor/_add.html", takes_context=True)
def rules_add(context, kind):
    user = context.get("user")
    return {
        "show": bool(user and user.is_superuser),
        "url": _with_next(reverse("rules:editor_add", args=[kind]), context),
    }


@register.inclusion_tag("rules/editor/_actions.html", takes_context=True)
def rules_actions(context, entry, kind):
    user = context.get("user")
    show = bool(user and user.is_superuser)
    return {
        "show": show,
        "entry": entry,
        "edit_url": _with_next(reverse("rules:editor_edit", args=[kind, entry.pk]), context) if show else "",
        "delete_url": _with_next(reverse("rules:editor_delete", args=[kind, entry.pk]), context) if show else "",
    }

"""Pages of the rules editor and the reset to the standard data.

Only the superadmin may use them: the rules are shared by every user and
every settlement. Everyone else gets "403 forbidden".
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .editor import KINDS, entry_form, rules_formset
from .reset import ResetBlocked, extra_entries, reset_to_standard
from .usage import settlements_using


def superuser_required(view):
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def _next(request):
    """Where to go after saving or deleting: ?next= (a catalog page), if it
    is an address on this site; otherwise ""."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
            target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return ""


def _kind(key):
    if key not in KINDS:
        raise Http404("No such kind of rules entry.")
    return KINDS[key]


@superuser_required
def editor_index(request):
    from .checks import rules_audit

    kinds = [(kind, kind.model.objects.count()) for kind in KINDS.values()]
    return render(request, "rules/editor/index.html", {"kinds": kinds, "audit": rules_audit()})


@superuser_required
def editor_list(request, kind):
    kind = _kind(kind)
    entries = kind.model.objects.all().order_by("name")
    query = request.GET.get("q", "").strip()
    if query:
        entries = entries.filter(name__icontains=query)
    return render(request, "rules/editor/list.html", {
        "kind": kind, "entries": entries, "query": query,
    })


@superuser_required
def editor_edit(request, kind, pk=None):
    """Add (pk None) or edit one entry, with its weight rules if it has any."""
    kind = _kind(kind)
    entry = get_object_or_404(kind.model, pk=pk) if pk else None
    Form = entry_form(kind)
    Rules = rules_formset(kind)
    if request.method == "POST":
        form = Form(request.POST, instance=entry)
        rules = Rules(request.POST, instance=form.instance, prefix="rules") if Rules else None
        if form.is_valid() and (rules is None or rules.is_valid()):
            with transaction.atomic():
                entry = form.save()
                if rules is not None:
                    rules.instance = entry
                    rules.save()
            messages.success(request, _("%(name)s saved.") % {"name": entry})
            return redirect(_next(request) or reverse("rules:editor_list", args=[kind.key]))
    else:
        form = Form(instance=entry)
        rules = Rules(instance=entry, prefix="rules") if Rules else None
    view_url = (reverse(kind.detail_url, args=[entry.slug])
                if entry and kind.detail_url and entry.is_active else None)
    return render(request, "rules/editor/form.html", {
        "kind": kind, "entry": entry, "form": form, "rules": rules, "view_url": view_url,
        "next": _next(request),
    })


@superuser_required
def editor_delete(request, kind, pk):
    """Ask first; refuse while a settlement uses the entry."""
    kind = _kind(kind)
    entry = get_object_or_404(kind.model, pk=pk)
    used_by = settlements_using(entry)
    if request.method == "POST" and not used_by:
        name = str(entry)
        try:
            entry.delete()
        except ProtectedError:
            messages.error(request, _("%(name)s is still needed by other rules data "
                                      "(e.g. a source with entries).") % {"name": name})
            return redirect("rules:editor_list", kind=kind.key)
        messages.success(request, _("%(name)s deleted.") % {"name": name})
        target = _next(request)
        # The deleted entry's own page is gone: back to the editor list then.
        if not target or (kind.detail_url and target.split("?")[0].rstrip("/").endswith("/" + entry.slug)):
            target = reverse("rules:editor_list", args=[kind.key])
        return redirect(target)
    return render(request, "rules/editor/delete.html", {
        "kind": kind, "entry": entry, "used_by": used_by, "next": _next(request),
    })


@superuser_required
def reset_confirm(request):
    """What a reset would do, with the button to run it."""
    extras = extra_entries()
    return render(request, "rules/editor/reset.html", {
        "extras": [(KIND_LABELS.get(model, model._meta.verbose_name_plural), rows)
                   for model, rows in extras.items()],
    })


@superuser_required
@require_POST
def reset_run(request):
    try:
        deleted = reset_to_standard()
    except ResetBlocked as blocked:
        return render(request, "rules/editor/reset.html", {
            "blocked": [(entry, settlements) for entry, settlements in blocked.used.items()],
        })
    count = sum(deleted.values())
    messages.success(request, _("All rules data is back to the standard (SRD) data. "
                                "%(count)s hand-added entries were deleted.") % {"count": count})
    return redirect("rules:editor_index")


KIND_LABELS = {kind.model: kind.label for kind in KINDS.values()}


@superuser_required
def settings_edit(request):
    """The rules-wide settings (one row), such as the resource price strength."""
    from .editor import SettingsForm
    from .models import RulesSettings

    settings = RulesSettings.current()
    form = SettingsForm(request.POST or None, instance=settings)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("The settings were saved."))
        return redirect("rules:editor_index")
    return render(request, "rules/editor/settings.html", {"form": form})

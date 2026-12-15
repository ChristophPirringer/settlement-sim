"""The plot hooks and rumours of a settlement (world/hooks.py)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from engine.rng import make_rng

from .hooks import add_hook, ensure_hooks, hook_rows, redraw_hooks, remove_hook, replace_hook
from .marks import page_marks
from .models import Bookmark, Hook, MarkKind, Note, Settlement


def _settlement(request, pk):
    return get_object_or_404(Settlement, pk=pk, owner=request.user)


@login_required
def hook_list(request, pk):
    settlement = _settlement(request, pk)
    ensure_hooks(settlement)
    rows = hook_rows(settlement, settlement.hooks.all())
    marks = {"settlement": settlement, "kind": MarkKind.HOOK, "lost": False}
    starred = set(Bookmark.objects.filter(**marks).values_list("key", flat=True))
    notes = {note.key: note for note in Note.objects.filter(**marks)}
    for row in rows:
        key = str(row["hook"].number)
        row["bookmark"] = {"kind": MarkKind.HOOK.value, "key": key, "on": key in starred}
        row["note"] = notes.get(key)
    return render(request, "world/hook_list.html", {
        "settlement": settlement, "rows": [row for row in rows if not row["hook"].used],
        "used": [row for row in rows if row["hook"].used]})


@login_required
def hook_detail(request, pk, number):
    settlement = _settlement(request, pk)
    hook = get_object_or_404(Hook, settlement=settlement, number=number)
    return render(request, "world/hook_detail.html", {
        "settlement": settlement, "row": hook_rows(settlement, [hook])[0],
        **page_marks(settlement, MarkKind.HOOK, str(number))})


@login_required
def rumour_list(request, pk):
    """What the players may read: the rumours alone, true and false mixed."""
    settlement = _settlement(request, pk)
    ensure_hooks(settlement)
    rumours = [rumour for row in hook_rows(settlement, settlement.hooks.filter(used=False)) for rumour in row["rumours"]]
    make_rng(settlement.seed, "rumour list").shuffle(rumours)
    return render(request, "world/rumour_list.html", {"settlement": settlement, "rumours": rumours})


NONE_LEFT = "The town has no other situation that would make a hook."


@login_required
@require_POST
def hook_add(request, pk):
    settlement = _settlement(request, pk)
    ensure_hooks(settlement)
    hook = add_hook(settlement)
    if hook is None:
        messages.error(request, _(NONE_LEFT))
        return redirect("world:hook_list", pk=pk)
    return redirect("world:hook_detail", pk=pk, number=hook.number)


@login_required
@require_POST
def hooks_redraw(request, pk):
    settlement = _settlement(request, pk)
    ensure_hooks(settlement)
    redraw_hooks(settlement)
    return redirect("world:hook_list", pk=pk)


@login_required
@require_POST
def hook_change(request, pk, number):
    """do: "used", "unused", "replace" or "remove"."""
    settlement = _settlement(request, pk)
    hook = get_object_or_404(Hook, settlement=settlement, number=number)
    what = request.POST.get("do")
    if what in ("used", "unused"):
        Hook.objects.filter(pk=hook.pk).update(used=what == "used")
    elif what == "replace":
        new = replace_hook(settlement, hook)
        if new is None:
            messages.error(request, _(NONE_LEFT))
        else:
            return redirect("world:hook_detail", pk=pk, number=new.number)
    elif what == "remove":
        remove_hook(hook)
        messages.success(request, _("The hook was removed."))
    return redirect("world:hook_list", pk=pk)

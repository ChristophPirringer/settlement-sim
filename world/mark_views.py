"""Bookmarks and notes: the list, and adding and removing them
(world/marks.py)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import NoteForm
from .marks import NOTE_KINDS, bring_up_to_date, find, mark_rows, save_note, set_bookmark
from .models import Bookmark, MarkKind, Note, Settlement


@login_required
def all_marks(request):
    """The bookmarks and notes of all the owner's settlements, by the names
    they had when last seen; the links look them up (mark_open)."""
    towns = {}
    for field, model in (("bookmarks", Bookmark), ("notes", Note)):
        for mark in model.objects.filter(settlement__owner=request.user).select_related("settlement"):
            town = towns.setdefault(mark.settlement_id, {"settlement": mark.settlement, "bookmarks": [], "notes": []})
            town[field].append(mark)
    return render(request, "world/all_marks.html", {
        "towns": sorted(towns.values(), key=lambda town: (town["settlement"].name.casefold(), town["settlement"].pk))})


@login_required
def mark_open(request, pk, what, mark_id):
    """To whatever a bookmark or note is on; to the list if it is lost."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    model = {"bookmark": Bookmark, "note": Note}.get(what)
    if model is None:
        raise Http404("No such list.")
    mark = get_object_or_404(model, pk=mark_id, settlement=settlement)
    bring_up_to_date(settlement, [mark.kind])
    mark.refresh_from_db()
    target = None if mark.lost else find(settlement, [(mark.kind, mark.key)]).get((mark.kind, mark.key))
    return redirect(target.url if target else reverse("world:mark_list", args=[settlement.pk]))


@login_required
def mark_list(request, pk):
    """Everything the owner has bookmarked or written a note on."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    return render(request, "world/mark_list.html", {"settlement": settlement, **mark_rows(settlement)})


@login_required
@require_POST
def bookmark_set(request, pk):
    """Add (on=1) or remove (on=0) a bookmark by kind and key. The map asks
    with script and gets JSON; a page's button comes back to that page."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    kind, key = request.POST.get("kind", ""), request.POST.get("key", "")
    on = request.POST.get("on") == "1"
    target = set_bookmark(settlement, kind, key, on) if kind in MarkKind.values else None
    if target is None:
        raise Http404("Nothing to bookmark here.")
    if request.headers.get("X-Bookmark") == "1":
        return JsonResponse({"on": on})
    return redirect(target.url)


@login_required
@require_POST
def note_save(request, pk):
    """Write the first note on a person or business, from their page."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    kind, key = request.POST.get("kind", ""), request.POST.get("key", "")
    if kind not in NOTE_KINDS:
        raise Http404("No notes on this.")
    form = NoteForm(request.POST)
    del form.fields["created_at"]  # now
    good = form.is_valid()
    target = (save_note(settlement, kind, key, form.cleaned_data["text"]) if good
              else find(settlement, [(kind, key)]).get((kind, key)))
    if target is None:
        raise Http404("Nothing to write a note on here.")
    if good:
        messages.success(request, _("Note saved."))
    else:
        messages.error(request, _("The note was not saved: %(reason)s")
                       % {"reason": " ".join(form.errors.get("text", []))})
    return redirect(target.url)


def _note(request, pk, note_id):
    """The note, and where its edit and delete pages lead back to: the list
    they were opened from (?back=), else the page of whom it is on."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    note = get_object_or_404(Note, pk=note_id, settlement=settlement)
    back = {"all": reverse("world:all_marks"), "list": reverse("world:mark_list", args=[pk])}.get(
        request.GET.get("back"), reverse("world:mark_open", args=[pk, "note", note_id]))
    return settlement, note, back


@login_required
def note_edit(request, pk, note_id):
    settlement, note, back = _note(request, pk, note_id)
    form = NoteForm(request.POST or None, instance=note)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Note saved."))
        return redirect(back)
    return render(request, "world/note_edit.html", {
        "settlement": settlement, "note": note, "form": form, "back": back})


@login_required
def note_delete(request, pk, note_id):
    settlement, note, back = _note(request, pk, note_id)
    if request.method == "POST":
        if "back" not in request.GET and not note.lost:
            # The page it is on, looked up while the note still exists.
            back = mark_open(request, pk, "note", note_id).url
        note.delete()
        messages.success(request, _("Note deleted."))
        return redirect(back)
    return render(request, "world/note_confirm_delete.html", {
        "settlement": settlement, "note": note, "back": back})


@login_required
@require_POST
def mark_remove(request, pk, what, mark_id):
    """Remove one row of the list, lost ones included."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    model = {"bookmark": Bookmark, "note": Note}.get(what)
    if model is None:
        raise Http404("No such list.")
    get_object_or_404(model, pk=mark_id, settlement=settlement).delete()
    return redirect("world:mark_list", pk=settlement.pk)

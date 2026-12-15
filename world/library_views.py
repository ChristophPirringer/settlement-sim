"""The people and businesses a user saved under their account (world/library.py)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .library import SAVED_MOST, LibraryFull, put_into, save_business, save_person, saved_entries, saved_from
from .marks import business_mark_key
from .models import Person, SavedEntry, Settlement
from .transfer import TransferError
from .transfer_views import download, report_import


@login_required
def library(request):
    entries = list(saved_entries(request.user))
    return render(request, "world/library.html", {
        "sections": [(title, rows) for title, rows in (
            (_("People"), [e for e in entries if e.kind == SavedEntry.Kind.PERSON]),
            (_("Businesses"), [e for e in entries if e.kind == SavedEntry.Kind.BUSINESS])) if rows],
        "settlements": Settlement.objects.filter(owner=request.user).order_by("name", "pk"),
    })


def _set_saved(request, settlement, kind, key, save, thing):
    """The button on a page, like the one for bookmarks: on=1 saves the
    person or business in the account, on=0 removes the copy."""
    if request.POST.get("on") == "0":
        saved_from(settlement, kind, key).delete()
        return
    try:
        save(thing)
    except LibraryFull:
        messages.error(request, _("Your account holds at most %(most)s saved people and businesses. "
                                  "Delete some first.") % {"most": SAVED_MOST})


@login_required
@require_POST
def person_save(request, pk, number):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(Person.records.select_related("race", "character_class", "profession", "settlement"),
                               settlement=settlement, index=number - 1)
    _set_saved(request, settlement, SavedEntry.Kind.PERSON, str(number), save_person, person)
    return redirect("world:person_detail", pk=settlement.pk, number=number)


@login_required
@require_POST
def business_save(request, pk, business_id):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    business = get_object_or_404(settlement.businesses.select_related("business_type", "deity", "settlement"),
                                 pk=business_id)
    _set_saved(request, settlement, SavedEntry.Kind.BUSINESS, business_mark_key(business), save_business, business)
    return redirect("world:business_detail", pk=settlement.pk, business_id=business.pk)


@login_required
@require_POST
def library_import(request):
    """Put the chosen entries (entry=<id>, several times) into a settlement."""
    chosen = request.POST.get("settlement", "")
    if not chosen.isdecimal():
        messages.error(request, _("Choose a settlement."))
        return redirect("world:library")
    settlement = get_object_or_404(Settlement, pk=chosen, owner=request.user)
    ids = [value for value in request.POST.getlist("entry") if value.isdecimal()]
    entries = list(SavedEntry.objects.filter(owner=request.user, pk__in=ids))
    if not entries:
        messages.error(request, _("Choose whom or what to add."))
        return redirect("world:library")
    try:
        report, people, businesses = put_into(settlement, entries)
    except TransferError as error:
        messages.error(request, str(error))
        return redirect("world:library")
    report_import(request, report)
    if not settlement.people_fingerprint:
        messages.warning(request, _("The people of this settlement have not been generated yet. Generating them "
                                    "replaces everyone in it, so add your saved people afterwards."))
    # To what was added if it is one, else to the list it is in.
    if len(people) + len(businesses) == 1:
        if people:
            return redirect("world:person_detail", pk=settlement.pk, number=people[0])
        slug, _sign, number = businesses[0].partition("#")
        business = settlement.businesses.get(business_type__slug=slug, number=number)
        return redirect("world:business_detail", pk=settlement.pk, business_id=business.pk)
    return redirect("world:business_list" if businesses and not people else
                    "world:person_list" if people and not businesses else "world:settlement_detail", pk=settlement.pk)


@login_required
def library_file(request, entry_id):
    """The entry as a file, the same as the export."""
    entry = get_object_or_404(SavedEntry, pk=entry_id, owner=request.user)
    name = slugify(entry.name) or "saved"
    if entry.kind == SavedEntry.Kind.PERSON:
        return download(bytes(entry.data), f"{name}.csv", "text/csv; charset=utf-8")
    return download(bytes(entry.data), f"{name}.zip", "application/zip")


@login_required
def library_delete(request, entry_id):
    entry = get_object_or_404(SavedEntry.objects.defer("data"), pk=entry_id, owner=request.user)
    if request.method == "POST":
        entry.delete()
        messages.success(request, _("%(name)s is no longer saved in your account.") % {"name": entry.name})
        return redirect("world:library")
    return render(request, "world/library_confirm_delete.html", {"entry": entry})

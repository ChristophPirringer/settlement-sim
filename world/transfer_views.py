"""Downloads and uploads of people, businesses and settlements (world/transfer.py)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.text import slugify
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import transfer
from .forms import ImportForm
from .details import ensure_details
from .relationships import ensure_relationships
from .models import Person, Settlement
from .views import filter_people, people_filters


def _download(data, filename, content_type):
    response = HttpResponse(data, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _name(text, fallback):
    return slugify(text) or fallback


@login_required
def person_export(request, pk, number):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(Person.records, settlement=settlement, index=number - 1)
    ensure_details(person)
    ensure_relationships(person)
    data = transfer.people_csv(Person.records.filter(pk=person.pk))
    return _download(data, f"{_name(person.full_name, 'person')}.csv", "text/csv; charset=utf-8")


@login_required
def people_export(request, pk):
    """The inhabitants shown in the people list (with its filters)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    people = filter_people(settlement.people.all(), people_filters(request))
    data = transfer.people_csv(people)
    return _download(data, f"{_name(settlement.name, 'settlement')}-people.csv", "text/csv; charset=utf-8")


@login_required
def business_export(request, pk, business_id):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    business = get_object_or_404(settlement.businesses, pk=business_id)
    data = transfer.businesses_zip(settlement, settlement.businesses.filter(pk=business.pk))
    name = _name(f"{business.business_type.name}-{business.number}", "business")
    return _download(data, f"{name}.zip", "application/zip")


@login_required
def businesses_export(request, pk):
    """The businesses shown in the business list (?type=, ?deity=)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    businesses = settlement.businesses.all()
    if request.GET.get("type"):
        businesses = businesses.filter(business_type__slug=request.GET["type"])
    if request.GET.get("deity"):
        businesses = businesses.filter(deity__slug=request.GET["deity"])
    data = transfer.businesses_zip(settlement, businesses)
    return _download(data, f"{_name(settlement.name, 'settlement')}-businesses.zip", "application/zip")


@login_required
def settlement_export(request, pk):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    return _download(transfer.settlement_zip(settlement), f"{_name(settlement.name, 'settlement')}.zip",
                     "application/zip")


def _report(request, report):
    messages.success(request, _("Imported %(people)s people and %(businesses)s businesses.")
                     % {"people": report["people"], "businesses": report["businesses"]})
    for warning in report["warnings"][:20]:
        messages.warning(request, warning)
    if len(report["warnings"]) > 20:
        messages.warning(request, _("… and %(count)s more notes.") % {"count": len(report["warnings"]) - 20})


@login_required
@require_POST
def import_into_settlement(request, pk):
    """People or businesses (with their people) into this settlement.

    kind (a form field): "people" takes only a people CSV, "businesses"
    only a businesses ZIP; without it (the settlement page) either."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    kind = request.POST.get("kind", "")
    back = {"people": "world:person_list", "businesses": "world:business_list"}.get(
        kind, "world:settlement_detail")
    form = ImportForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, _("Choose a file to import."))
        return redirect(back, pk=settlement.pk)
    try:
        content = transfer.read_upload(form.cleaned_data["file"])
        if kind == "people" and ("businesses" in content or "settlement" in content):
            raise transfer.TransferError(
                _("Only people can be imported here (a people CSV file). Import businesses on the businesses page."))
        if kind == "businesses" and "businesses" not in content:
            raise transfer.TransferError(
                _("Only businesses can be imported here (a businesses ZIP file). Import people on the people page."))
        report = transfer.import_into(settlement, content)
    except transfer.TransferError as error:
        messages.error(request, str(error))
        return redirect(back, pk=settlement.pk)
    _report(request, report)
    return redirect(back, pk=settlement.pk)


@login_required
@require_POST
def settlement_import(request):
    """A new settlement from a settlement ZIP."""
    form = ImportForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, _("Choose a file to import."))
        return redirect("world:settlement_list")
    try:
        content = transfer.read_upload(form.cleaned_data["file"])
        settlement, report = transfer.import_settlement(request.user, content)
    except transfer.TransferError as error:
        messages.error(request, str(error))
        return redirect("world:settlement_list")
    _report(request, report)
    return redirect("world:settlement_detail", pk=settlement.pk)

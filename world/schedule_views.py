"""The daily schedules on the pages (world/schedules.py): a person's other
day, and the town at a time of day on the map."""
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from engine.schedules import SLOTS

from . import schedules
from .models import Person, Settlement


def _settlement(request, pk):
    return get_object_or_404(Settlement, pk=pk, owner=request.user)


@login_required
@require_POST
def person_another_day(request, pk, number):
    """Another day for this one person (back=1: the town's day again)."""
    settlement = _settlement(request, pk)
    person = get_object_or_404(Person.objects.select_related("settlement"), settlement=settlement,
                               index=number - 1)
    if request.POST.get("back") == "1":
        Person.objects.filter(pk=person.pk).update(day=None)
        schedules.forget(settlement.pk)
    else:
        schedules.another_day(person)
    return redirect(reverse("world:person_detail", args=[settlement.pk, number]) + "?shown=day#day")


def _slot(request):
    try:
        slot = int(request.GET.get("t", "24"))
    except ValueError:
        raise Http404("No such time.")
    if not 0 <= slot < SLOTS:
        raise Http404("No such time.")
    return slot


@login_required
def map_day(request, pk):
    """The town at a time of day as JSON: {"status"}, and when the day is
    ready {"kind", "dots", "totals"}. Asking starts making the day."""
    settlement = _settlement(request, pk)
    slot = _slot(request)
    if request.GET.get("check") == "0":
        day = schedules.cached_day(settlement.pk)
        state = {"status": "ready", "day": day} if day else schedules.town_day_state(settlement)
    else:
        state = schedules.town_day_state(settlement)
    if state["status"] != "ready":
        return JsonResponse({"status": state["status"]})
    day = state["day"]
    found = day.at(slot)
    return JsonResponse({"status": "ready", "kind": day.label, "day_kind": day.kind, "t": slot,
                         "dots": found["dots"],
                         "totals": schedules.total_rows(found["totals"])})


@login_required
def map_day_person(request, pk, person_id):
    """One dot of the map: who it is and what they are doing."""
    settlement = _settlement(request, pk)
    slot = _slot(request)
    day = schedules.cached_day(settlement.pk)
    if day is None or person_id not in day.plans:
        raise Http404("No such person today.")
    found = schedules.person_at(settlement, day, person_id, slot)
    if found is None:
        raise Http404("No such person.")
    return JsonResponse(found)


@login_required
@require_POST
def map_new_day(request, pk):
    """The next day for the whole town."""
    settlement = _settlement(request, pk)
    schedules.new_day(settlement)
    return JsonResponse({"day": settlement.day})

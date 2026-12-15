"""The owner's markers on the town map, saved from the map page's script, and
the click on a business's symbol where no buildings are drawn."""
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import MarkerForm
from .map_symbols import marker_row
from .marks import is_bookmarked
from .models import MARKERS_MOST, Business, MapMarker, Settlement
from .townmap import business_info, ensure_map



@login_required
@require_POST
def marker_save(request, pk):
    """Add a marker, or change the one with the given id."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    data = ensure_map(settlement)
    number = request.POST.get("id", "")
    if number:
        marker = get_object_or_404(MapMarker, pk=number if number.isdecimal() else 0, settlement=settlement)
    else:
        marker = MapMarker(settlement=settlement)
        if settlement.map_markers.count() >= MARKERS_MOST:
            return JsonResponse({"error": _("A map holds at most %(most)s markers.") % {"most": MARKERS_MOST}},
                                status=400)
    was = (marker.x, marker.y)
    form = MarkerForm(request.POST, instance=marker, radius=data["radius"])
    if not form.is_valid():
        return JsonResponse({"error": " ".join(
            f"{form.fields[name].label}: {' '.join(errors)}" if name in form.fields else " ".join(errors)
            for name, errors in form.errors.items())}, status=400)
    marker = form.save(commit=False)
    if (marker.x, marker.y) != was:
        marker.map_fingerprint = settlement.map_fingerprint
    marker.save()
    return JsonResponse(marker_row(settlement, marker))


@login_required
@require_POST
def marker_delete(request, pk, marker_id):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    get_object_or_404(MapMarker, pk=marker_id, settlement=settlement).delete()
    return JsonResponse({"deleted": marker_id})


@login_required
def map_business(request, pk, business_id):
    """One business as JSON, for the panel of a city drawn in blocks."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    business = get_object_or_404(
        Business.objects.select_related("business_type", "owner", "street", "district"),
        pk=business_id, settlement=settlement)
    info = business_info(settlement, business)
    info["mark"]["on"] = is_bookmarked(settlement, info["mark"]["kind"], info["mark"]["key"])
    return JsonResponse(info)

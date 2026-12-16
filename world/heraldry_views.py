"""The coat of arms: its picture, "draw another" and the hand editor
(world/heraldry.py, engine/heraldry.py)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from engine.heraldry import svg
from rules.models import Deity

from .forms import ArmsForm, arms_initial
from .heraldry import arms_of, draw_another, drop_edits, edited, save_design
from .models import Settlement


def _deities():
    return list(Deity.objects.order_by("name").values_list("slug", "name"))


@login_required
@never_cache
def arms_svg(request, pk):
    """The arms as a picture: the shield, or with ?banner=1 the banner. With
    ?preview=1 and the editor's fields: those arms, unsaved (the editor's
    live picture); fields that do not check out show the stored arms."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    arms = arms_of(settlement)
    if request.GET.get("preview") == "1":
        form = ArmsForm(request.GET, deities=_deities())
        if form.is_valid():
            arms = form.arms()
    banner = request.GET.get("banner") == "1"
    return HttpResponse(svg(arms, banner=banner, prefix="b" if banner else "a"), content_type="image/svg+xml")


@login_required
@require_POST
def arms_redraw(request, pk):
    """Draw another coat of arms from the settlement's facts."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    draw_another(settlement)
    messages.success(request, _("New arms are drawn."))
    if request.POST.get("next") == "edit":
        return redirect("world:arms_edit", pk=settlement.pk)
    return redirect("world:settlement_detail", pk=settlement.pk)


@login_required
def arms_edit(request, pk):
    """Edit the arms by hand; or go back to the drawn ones."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    deities = _deities()
    if request.method == "POST":
        if request.POST.get("action") == "reset":
            drop_edits(settlement)
            messages.success(request, _("The arms are drawn from the settlement again."))
            return redirect("world:arms_edit", pk=settlement.pk)
        form = ArmsForm(request.POST, deities=deities)
        if form.is_valid():
            save_design(settlement, form.arms())
            messages.success(request, _("The arms are saved."))
            return redirect("world:arms_edit", pk=settlement.pk)
    else:
        form = ArmsForm(initial=arms_initial(arms_of(settlement)), deities=deities)
    return render(request, "world/arms_edit.html", {"settlement": settlement, "form": form, "edited": edited(settlement)})

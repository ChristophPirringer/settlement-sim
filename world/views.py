from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from engine.apportion import apportion
from engine.demographics import devout_population
from engine.parameters import PARAMETERS
from rules.models import CharacterClass, Deity
from rules.weighting import class_weights, deity_weights

from .forms import SettlementForm
from .models import Settlement


def _rows(counts, names):
    """Turn {slug: count} into rows, biggest first, leaving out zero counts.

    Each row has the slug, the display name, the count and the share of
    the rows' total in percent.
    """
    total = sum(counts.values())
    rows = [
        {"slug": slug, "name": names[slug], "count": count, "share": count / total * 100}
        for slug, count in counts.items()
        if count > 0
    ]
    # Biggest first; the name decides ties so the order is stable.
    rows.sort(key=lambda row: (-row["count"], row["name"]))
    return rows


@login_required
def settlement_list(request):
    # Only the logged-in user's own settlements.
    settlements = Settlement.objects.filter(owner=request.user)
    return render(request, "world/settlement_list.html", {"settlements": settlements})


@login_required
def settlement_create(request):
    if request.method == "POST":
        form = SettlementForm(request.POST, owner=request.user)
        if form.is_valid():
            settlement = form.save()
            messages.success(request, _("Settlement created."))
            # Redirect after a successful POST, so F5 cannot submit it twice.
            return redirect("world:settlement_detail", pk=settlement.pk)
    else:
        form = SettlementForm(owner=request.user)
    return render(
        request, "world/settlement_form.html", {"form": form, "heading": _("New settlement")}
    )


@login_required
def settlement_detail(request, pk):
    # The owner filter is the access control: someone else's settlement
    # simply does not exist for this user (404, not "forbidden").
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    parameters = settlement.effective_parameters
    tags = settlement.tag_set
    population = settlement.population

    # Every inhabitant has exactly one class, so the class counts add up
    # to the population.
    class_names = dict(CharacterClass.objects.values_list("slug", "name"))
    class_weight_map = class_weights(parameters, tags)
    # With no classes loaded (or every class ruled out) there is nobody to
    # split the population between, so the preview is simply empty.
    if any(weight > 0 for weight in class_weight_map.values()):
        class_counts = apportion(population, class_weight_map)
    else:
        class_counts = {}

    # Only some inhabitants follow a deity. If every deity were ruled out
    # (possible only with unusual rules), nobody follows one.
    deity_names = dict(Deity.objects.values_list("slug", "name"))
    deity_weight_map = deity_weights(parameters, tags)
    possible = [slug for slug, weight in deity_weight_map.items() if weight > 0]
    devout = devout_population(population, parameters["religiosity"]) if possible else 0
    deity_counts = apportion(devout, deity_weight_map) if devout else {}
    deity_rows = _rows(deity_counts, deity_names)

    context = {
        "settlement": settlement,
        "sliders": [(PARAMETERS[name], value) for name, value in parameters.items()],
        "class_rows": _rows(class_counts, class_names),
        "religiosity": parameters["religiosity"],
        "deity_rows": deity_rows,
        "deity_total": devout,
        "unaffiliated": population - devout,
        "excluded_deities": len(deity_weight_map) - len(possible),
        # Deities that are possible here but got no follower at this size.
        "deities_without_followers": len(possible) - len(deity_rows),
    }
    return render(request, "world/settlement_detail.html", context)


@login_required
def settlement_edit(request, pk):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    if request.method == "POST":
        form = SettlementForm(request.POST, instance=settlement, owner=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, _("Settlement saved."))
            return redirect("world:settlement_detail", pk=settlement.pk)
    else:
        form = SettlementForm(instance=settlement, owner=request.user)
    return render(
        request, "world/settlement_form.html", {"form": form, "heading": _("Edit settlement")}
    )


@login_required
def settlement_delete(request, pk):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    if request.method == "POST":
        settlement.delete()
        messages.success(request, _("Settlement deleted."))
        return redirect("world:settlement_list")
    # A plain GET only asks for confirmation and deletes nothing.
    return render(request, "world/settlement_confirm_delete.html", {"settlement": settlement})
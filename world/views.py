from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from engine.apportion import apportion
from engine.demographics import devout_population
from engine.faiths import distribute_faiths
from engine.parameters import PARAMETERS
from engine.presence import distribute
from engine.races import race_weights
from rules.models import CharacterClass, Deity, Race
from rules.weighting import class_weights, deity_weights, race_base_weights

from .forms import SettlementForm
from .models import Settlement
from .previews import business_rows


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

    # Classes: every inhabitant has exactly one class, so the counts add up
    # to the population. With no classes loaded (or every class ruled out)
    # there is nobody to split the population between, so the preview is empty.
    class_names = dict(CharacterClass.objects.values_list("slug", "name"))
    class_weight_map = class_weights(parameters, tags)
    if any(weight > 0 for weight in class_weight_map.values()):
        class_counts = apportion(population, class_weight_map)
    else:
        class_counts = {}

    # Races: the dominant race(s) take a share set by the homogeneity slider;
    # the other races share the rest by their base weights (engine/races.py).
    # Rare races (under 5%) may not exist at all; dominant races always do.
    race_names = dict(Race.objects.filter(is_active=True).values_list("slug", "name"))
    dominant = list(settlement.dominant_races.filter(is_active=True))
    dominant_slugs = [race.slug for race in dominant]
    race_rows = []
    races_absent = 0
    # None means "races unknown": deity race affinity is then ignored.
    race_shares = None
    if dominant_slugs:
        weights = race_weights(parameters["homogeneity"], dominant_slugs, race_base_weights())
        counts = distribute(
            settlement.seed, "races", population, weights, always=dominant_slugs
        )
        race_rows = _rows(counts, race_names)
        for row in race_rows:
            row["dominant"] = row["slug"] in dominant_slugs
        races_absent = len(race_names) - len(race_rows)
        race_shares = {slug: count / population for slug, count in counts.items()}
    # Settlements created before races existed have no dominant race, so they
    # keep the empty list and 0.

    # Deities: only some inhabitants follow one. A settlement has a handful of
    # established faiths (engine/faiths.py), chosen by weight, and everyone
    # who is devout follows one of them. The weights depend on the deity's
    # rank, the weight rules and how common its tied races are here.
    deity_names = dict(Deity.objects.values_list("slug", "name"))
    deity_weight_map = deity_weights(parameters, tags, race_shares)
    possible = [slug for slug, weight in deity_weight_map.items() if weight > 0]
    devout = devout_population(population, parameters["religiosity"]) if possible else 0
    deity_counts = (
        distribute_faiths(settlement.seed, "deities", devout, deity_weight_map)
        if devout
        else {}
    )
    deity_rows = _rows(deity_counts, deity_names)

    # Businesses: how many of each kind the population supports (engine/businesses.py).
    businesses, businesses_ruled_out = business_rows(settlement)

    context = {
        "settlement": settlement,
        "sliders": [(PARAMETERS[name], value) for name, value in parameters.items()],
        "race_rows": race_rows,
        "business_rows": businesses,
        "business_total": sum(row["count"] for row in businesses),
        "businesses_ruled_out": businesses_ruled_out,
        "dominant_names": [race.name for race in dominant],
        "races_absent": races_absent,
        "class_rows": _rows(class_counts, class_names),
        "religiosity": parameters["religiosity"],
        "deity_rows": deity_rows,
        "deity_total": devout,
        "unaffiliated": population - devout,
        "excluded_deities": len(deity_weight_map) - len(possible),
        # Deities that are possible here but have no established following.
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
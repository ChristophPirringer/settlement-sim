from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from engine.abilities import ABILITIES
from engine.combat import derived_stats
from engine.demographics import devout_population
from engine.faiths import distribute_faiths, racial_patrons
from engine.noise import NOISE, jitter_weights
from engine.parameters import PARAMETERS
from rules.models import CharacterClass, Deity, Race
from rules.weighting import deity_weights

from .forms import SettlementForm
from .generation import GENERATION_LIMIT, GenerationError, generate_people, people_status
from .models import AgeGroup, MaritalStatus, Settlement, Sex
from .couples import couple_stats
from .previews import business_rows, class_counts, highest_levels, race_counts

PEOPLE_PER_PAGE = 50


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

    # Classes: the exact numbers for this settlement's seed (world/previews.py).
    # The generated people follow them exactly. With no classes loaded the
    # result is empty.
    class_names = dict(CharacterClass.objects.values_list("slug", "name"))
    class_rows = _rows(class_counts(settlement), class_names)
    tops = highest_levels(settlement)
    for row in class_rows:
        row["highest_level"] = tops[row["slug"]]

    # Races: the dominant race(s) take a share set by the homogeneity slider;
    # the other races share the rest (world/previews.py, engine/races.py).
    # Rare races (under 5%) may not exist at all; dominant races always do.
    race_names = dict(Race.objects.filter(is_active=True).values_list("slug", "name"))
    dominant = list(settlement.dominant_races.filter(is_active=True))
    counts, dominant_slugs = race_counts(settlement)
    race_rows = []
    races_absent = 0
    # None means "races unknown": deity race affinity is then ignored.
    race_shares = None
    if counts:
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
    # rank, the weight rules, how common its tied races are here, and a
    # little seeded noise.
    deity_names = dict(Deity.objects.values_list("slug", "name"))
    deity_weight_map = jitter_weights(
        settlement.seed, "faiths",
        deity_weights(parameters, tags, race_shares), NOISE["faiths"],
    )
    possible = [slug for slug, weight in deity_weight_map.items() if weight > 0]
    devout = devout_population(population, parameters["religiosity"]) if possible else 0

    # Every sizeable race (and every dominant race) has its racial patron
    # among the established faiths (engine/faiths.py).
    deity_affinities = dict(
        Deity.objects.filter(is_active=True).values_list("slug", "racial_affinity")
    )
    patrons = (
        racial_patrons(race_shares, deity_affinities, deity_weight_map, always=dominant_slugs)
        if race_shares
        else []
    )
    deity_counts = (
        distribute_faiths(
            settlement.seed, "deities", devout, deity_weight_map, patrons=patrons
        )
        if devout
        else {}
    )
    deity_rows = _rows(deity_counts, deity_names)
    for row in deity_rows:
        row["patron"] = row["slug"] in patrons

    # Businesses: how many of each kind the population supports (engine/businesses.py).
    businesses, businesses_ruled_out = business_rows(settlement)

    # The stored people: how many exist, and whether they still match the inputs.
    people_count = settlement.people.count()

    context = {
        "settlement": settlement,
        "sliders": [(PARAMETERS[name], value) for name, value in parameters.items()],
        "race_rows": race_rows,
        "business_rows": businesses,
        "business_total": sum(row["count"] for row in businesses),
        "businesses_ruled_out": businesses_ruled_out,
        "dominant_names": [race.name for race in dominant],
        "races_absent": races_absent,
        "class_rows": class_rows,
        "religiosity": parameters["religiosity"],
        "deity_rows": deity_rows,
        "deity_total": devout,
        "unaffiliated": population - devout,
        "excluded_deities": len(deity_weight_map) - len(possible),
        # Deities that are possible here but have no established following.
        "deities_without_followers": len(possible) - len(deity_rows),
        "people_count": people_count,
        "people_status": people_status(settlement, people_count),
        "generation_limit": GENERATION_LIMIT,
        "can_generate": bool(dominant_slugs) and population <= GENERATION_LIMIT,
    }
    return render(request, "world/settlement_detail.html", context)


@login_required
def person_list(request, pk):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)

    # Fifty people per page. get_page never crashes: a bad or too large
    # page number gives the first or last page.
    people = settlement.people.select_related("race", "character_class", "partner")
    page = Paginator(people, PEOPLE_PER_PAGE).get_page(request.GET.get("page"))

    # The always-on effects of each race's traits (engine/effects.py), loaded
    # once for all races instead of once per person.
    race_effects = {
        race.pk: [effect for trait in race.traits.all() for effect in trait.effects]
        for race in Race.objects.prefetch_related("traits")
    }

    # The numbers that follow from class, abilities, size and racial effects
    # (engine/combat.py) are computed here and not stored, so they never go
    # stale. People generated before classes existed have no class: no numbers.
    rows = []
    for person in page.object_list:
        stats = None
        character_class = person.character_class
        if character_class is not None:
            stats = derived_stats(
                person.level,
                character_class.bab_progression,
                (
                    character_class.fort_progression,
                    character_class.ref_progression,
                    character_class.will_progression,
                ),
                {ability: getattr(person, f"{ability}_score") for ability in ABILITIES},
                person.race.size,
                race_effects[person.race_id],
            )
        rows.append((person, stats))

    def counted(field):
        """(value, number of people) pairs. order_by() clears the default
        ordering, so the database groups the rows cleanly."""
        return settlement.people.order_by().values_list(field).annotate(n=Count("id"))

    race_summary = sorted(counted("race__name"), key=lambda pair: (-pair[1], pair[0]))
    # People generated before classes existed have no class: shown as a dash.
    class_summary = sorted(
        ((name or "—", n) for name, n in counted("character_class__name")),
        key=lambda pair: (-pair[1], pair[0]),
    )
    level_summary = sorted(counted("level"))
    age_counts = dict(counted("age_group"))
    sex_counts = dict(counted("sex"))
    marital_counts = dict(counted("marital_status"))

    # The average of each ability score per age group, which shows the effect
    # of aging. The aliases avg_str, avg_dex, ... avoid clashing with the
    # model's own field names.
    averages = {
        row["age_group"]: row
        for row in settlement.people.order_by().values("age_group").annotate(
            **{f"avg_{ability}": Avg(f"{ability}_score") for ability in ABILITIES}
        )
    }
    ability_averages = [
        (label, [round(averages[value][f"avg_{ability}"], 1) for ability in ABILITIES])
        for value, label in AgeGroup.choices
        if value in averages
    ]

    context = {
        "settlement": settlement,
        "page": page,
        "rows": rows,
        "race_summary": race_summary,
        "class_summary": class_summary,
        "level_summary": level_summary,
        "age_summary": [(label, age_counts.get(value, 0)) for value, label in AgeGroup.choices],
        "sex_summary": [(label, sex_counts.get(value, 0)) for value, label in Sex.choices],
        "ability_averages": ability_averages,
        "marital_summary": [
            (label, marital_counts.get(value, 0)) for value, label in MaritalStatus.choices
        ],
        "couple_stats": couple_stats(settlement),
    }
    return render(request, "world/person_list.html", context)
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)

    # Fifty people per page. get_page never crashes: a bad or too large
    # page number gives the first or last page.
    people = settlement.people.select_related("race", "character_class")
    page = Paginator(people, PEOPLE_PER_PAGE).get_page(request.GET.get("page"))

    def counted(field):
        """(value, number of people) pairs. order_by() clears the default
        ordering, so the database groups the rows cleanly."""
        return settlement.people.order_by().values_list(field).annotate(n=Count("id"))

    race_summary = sorted(counted("race__name"), key=lambda pair: (-pair[1], pair[0]))
    # People generated before classes existed have no class: shown as a dash.
    class_summary = sorted(
        ((name or "—", n) for name, n in counted("character_class__name")),
        key=lambda pair: (-pair[1], pair[0]),
    )
    level_summary = sorted(counted("level"))
    age_counts = dict(counted("age_group"))
    sex_counts = dict(counted("sex"))

    # The average of each ability score per age group, which shows the effect
    # of aging. The aliases avg_str, avg_dex, ... avoid clashing with the
    # model's own field names.
    averages = {
        row["age_group"]: row
        for row in settlement.people.order_by().values("age_group").annotate(
            **{f"avg_{ability}": Avg(f"{ability}_score") for ability in ABILITIES}
        )
    }
    ability_averages = [
        (label, [round(averages[value][f"avg_{ability}"], 1) for ability in ABILITIES])
        for value, label in AgeGroup.choices
        if value in averages
    ]

    context = {
        "settlement": settlement,
        "page": page,
        "race_summary": race_summary,
        "class_summary": class_summary,
        "level_summary": level_summary,
        "age_summary": [(label, age_counts.get(value, 0)) for value, label in AgeGroup.choices],
        "sex_summary": [(label, sex_counts.get(value, 0)) for value, label in Sex.choices],
        "ability_averages": ability_averages,
    }
    return render(request, "world/person_list.html", context)


@login_required
@require_POST  # a plain GET gets "405 method not allowed": generating changes data
def people_generate(request, pk):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    try:
        count = generate_people(settlement)
    except GenerationError as error:
        messages.error(request, str(error))
        return redirect("world:settlement_detail", pk=settlement.pk)

    messages.success(request, _("%(count)s people generated.") % {"count": count})
    return redirect("world:person_list", pk=settlement.pk)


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
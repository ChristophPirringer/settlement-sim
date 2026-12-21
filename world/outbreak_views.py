"""Outbreaks in a settlement, diseases and cults, and a user's own diseases
(world/outbreaks.py, world/cults.py)."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_lazy, ngettext
from django.views.decorators.http import require_POST

from engine import cult as cult_engine
from engine.plague import CIRCLES, CITY_MAGIC, CLOSE_CIRCLES, DAYS_MOST, MEASURES, SPREAD
from rules.models import Alignment, Deity

from . import cults
from .districts import ensure_districts
from .models import MarkKind, Outbreak, OwnDisease, Person, Settlement, generate_seed
from .outbreaks import (
    CIRCLE_LABELS, CULT, OUTBREAKS_MOST, PLAGUE, START_KINDS, STATE_LABELS, STATES_OF, STEPS_OF, applied_outbreak,
    apply_day, clean_settings, disease_choices, has_people, next_number, on_day, outcome, relief, search_starts,
    set_start, some_start, start_target, suggested_measures, totals, undo,
)

SPREAD_FIELDS = {
    "household": (gettext_lazy("Everyone in the same household"), gettext_lazy("chance per day, in percent")),
    "family": (gettext_lazy("Close family living elsewhere"), gettext_lazy("chance per day, in percent")),
    "work": (gettext_lazy("At work"), gettext_lazy("people exposed per day")),
    "visits": (gettext_lazy("In taverns, baths, food shops and temples"), gettext_lazy("people exposed per day")),
    "district": (gettext_lazy("In the district"), gettext_lazy("people exposed per day")),
    "town": (gettext_lazy("Anywhere in town"), gettext_lazy("people exposed per day")),
}
MEASURE_FIELDS = {
    "sick_home": (gettext_lazy("The sick stay at home"), gettext_lazy("Nine in ten of them obey and no longer infect anyone outside their household.")),
    "close_visits": (gettext_lazy("Taverns, baths, shops and temples close"), gettext_lazy("All of them, in the whole town. Nobody is infected there any longer; food is handed out at the door.")),
    "close_districts": (gettext_lazy("Nobody leaves their district"), gettext_lazy("All districts are closed. The disease can no longer pass from one to another.")),
    "care": (gettext_lazy("Healers look after the sick"), gettext_lazy("Each healer has up to six patients at a time, who get a second chance at every saving throw.")),
    "magic": (gettext_lazy("Remove disease is cast"), gettext_lazy("The clerics, druids and paladins who help cast it as often as they can. Each casting cures one sick person.")),
}
PERCENT_WEEK, PEOPLE_WEEK = gettext_lazy("chance per week, in percent"), gettext_lazy("people approached per week")
CULT_SPREAD_FIELDS = {
    "household": (SPREAD_FIELDS["household"][0], PERCENT_WEEK), "family": (SPREAD_FIELDS["family"][0], PERCENT_WEEK),
    "friends": (gettext_lazy("Friends"), PERCENT_WEEK), "work": (SPREAD_FIELDS["work"][0], PEOPLE_WEEK),
    "visits": (SPREAD_FIELDS["visits"][0], PEOPLE_WEEK), "district": (SPREAD_FIELDS["district"][0], PEOPLE_WEEK),
    "town": (SPREAD_FIELDS["town"][0], PEOPLE_WEEK)}
CULT_MEASURE_FIELDS = {
    "arrests": (gettext_lazy("The watch arrests members"), gettext_lazy("About three in ten of those it looks into are arrested. Without its leader, the cult persuades people less easily.")),
    "sermons": (gettext_lazy("The temples preach against it"), gettext_lazy("Whoever hears them gets +2 on their Will saves. Each shrine, chapel and temple reaches an equal share of the people.")),
    "close_visits": (gettext_lazy("Taverns, baths, shops and temples are watched"), gettext_lazy("Nobody is approached there any longer.")),
}
# Measures that take people or places: the setting with their number (None:
# all), what the form and the outcome say of it.
COUNTS = {
    "care": ("healers", gettext_lazy("of %(total)s healers help"), gettext_lazy("%(count)s healers")),
    "magic": ("casters", gettext_lazy("of %(total)s casters help, the most able first"), gettext_lazy("%(count)s casters")),
    "sermons": ("temples", gettext_lazy("of %(total)s shrines, chapels and temples preach"),
                gettext_lazy("%(count)s shrines, chapels and temples")),
}
MEASURES_OF = {PLAGUE: MEASURE_FIELDS, CULT: CULT_MEASURE_FIELDS}
OUTDATED = gettext_lazy("This outbreak is real in the settlement at the moment. Undo that first.")


def _settlement(request, pk):
    return get_object_or_404(Settlement, pk=pk, owner=request.user)


def _outbreak(request, pk, number):
    settlement = _settlement(request, pk)
    outbreak = get_object_or_404(Outbreak, settlement=settlement, number=number)
    outbreak.settlement = settlement
    return settlement, outbreak


def _possible(settlement):
    """Whether there is anything to infect: people, or at least districts."""
    if has_people(settlement):
        return True
    ensure_districts(settlement)
    return settlement.districts.exists()


@login_required
def outbreak_list(request, pk):
    settlement = _settlement(request, pk)
    return render(request, "world/outbreak_list.html", {
        "settlement": settlement, "outbreaks": settlement.outbreaks.defer("result"), "possible": _possible(settlement)})


def _rows(fields, values, close):
    """The sliders of a form. close: the circles that are a percentage."""
    return [{"name": c, "label": label, "unit": unit, "value": values[c], "most": 100 if c in close else 2}
            for c, (label, unit) in fields.items()]


def _totals_of(settlement, what):
    """{setting: how many there are} for COUNTS; empty without people."""
    if not has_people(settlement):
        return {}
    if what == CULT:
        return {"temples": cults.temples(settlement)}
    help_ = relief(settlement)
    return {"healers": help_["healers"], "casters": help_["casters"]}


def _measure_rows(fields, settings, suggested, totals_, amounts):
    """amounts: {measure: what it comes to in this town}."""
    rows = []
    for name, (label, text) in fields.items():
        row = {"name": name, "label": label, "help": text, "value": settings["measures"][name], "usual": suggested[name],
               "amount": amounts.get(name, "")}
        if name in COUNTS and totals_.get(COUNTS[name][0]):
            setting, words, _short = COUNTS[name]
            total, chosen = totals_[setting], settings.get(setting)
            row["count"] = {"name": setting, "total": total, "value": total if chosen is None else min(chosen, total),
                            "words": words % {"total": total}}
        rows.append(row)
    return rows


def _all_is_none(settings, totals_):
    """All of them stays all, even if the town has more of them later."""
    for setting, total in totals_.items():
        if settings[setting] is not None and settings[setting] >= total:
            settings[setting] = None
    return settings


def _measures_taken(outbreak):
    """[(what the town does, when)] for the outcome."""
    rows = []
    for name, begins in outbreak.settings["measures"].items():
        if begins is None:
            continue
        label = str(MEASURES_OF[outbreak.what][name][0])
        count = outbreak.settings.get(COUNTS[name][0]) if name in COUNTS else None
        if count is not None:
            label += f" ({COUNTS[name][2] % {'count': count}})"
        rows.append((label, begins))
    return rows


def _amounts(settlement):
    """What the measures against a disease come to in this town."""
    found = {}
    if settlement.districts.count() < 2:
        found["close_districts"] = _("This settlement has no separate districts, so it would change nothing.")
    help_ = relief(settlement)
    if help_ is None:
        found["care"] = _("The people here are not generated: it is assumed that there are healers for everyone.")
        found["magic"] = _("The people here are not generated: it is assumed that %(count)s sick people are cured per day.") % {
            "count": max(1, round(settlement.population / CITY_MAGIC))}
        return found
    found["care"] = ngettext(
        "This town has %(count)s healer: at most %(patients)s patients at a time if they help.",
        "This town has %(count)s healers: at most %(patients)s patients at a time if all of them help.",
        help_["healers"]) % {"count": help_["healers"], "patients": help_["patients"]} if help_["healers"] else _(
        "This town has no healers, so it would change nothing.")
    weekly = help_["cures"] < 1
    found["magic"] = (_("%(count)s people here can cast it: at most about %(cures)s cured per week in the whole town.") if weekly else
                      _("%(count)s people here can cast it: at most about %(cures)s cured per day in the whole town.")) % {
        "count": help_["casters"], "cures": max(1, round(help_["cures"] * (7 if weekly else 1)))} if help_["casters"] else _(
        "Nobody here can cast it, so it would change nothing.")
    return found


def _form(request, settlement, outbreak, values):
    """The form with the given values: {"name", "disease", "kind", "key",
    "label", "settings"}."""
    settings, suggested = values["settings"], suggested_measures(settlement)
    return render(request, "world/outbreak_form.html", {
        "settlement": settlement, "outbreak": outbreak, "values": values, "diseases": disease_choices(request.user),
        "people": has_people(settlement), "days_most": DAYS_MOST,
        "spread": _rows(SPREAD_FIELDS, settings["spread"], CLOSE_CIRCLES),
        "measures": _measure_rows(MEASURE_FIELDS, settings, suggested, _totals_of(settlement, PLAGUE), _amounts(settlement)),
        "usual": SPREAD,
        "infections": {key: numbers["infection"] for _title, rows in disease_choices(request.user) for key, _n, numbers in rows}})


def _save(request, settlement, outbreak):
    """Take over the form. Returns a response: the outcome or the form."""
    post = request.POST
    choices = {key: numbers for _title, rows in disease_choices(request.user) for key, _name, numbers in rows}
    chosen = post.get("disease", "")
    if chosen in choices:
        disease = {**choices[chosen], "choice": chosen}
    elif chosen == "kept" and outbreak.pk:
        disease = outbreak.disease
    else:
        disease = None
    settings = clean_settings({
        "infection": disease["infection"] if disease else None, "spread": {c: post.get(f"spread_{c}") for c in CIRCLES},
        "measures": {m: post.get(f"measure_{m}") for m in MEASURES},
        **{f: post.get(f) for f in ("days", "weak_die", "source_days", "source_people", "healers", "casters")}})
    _all_is_none(settings, _totals_of(settlement, PLAGUE))
    kind, key = post.get("kind", ""), post.get("key", "")
    seed = outbreak.seed or generate_seed()
    if disease and not kind:
        kind, key = some_start(settlement, disease["infection"], seed) or ("", "")
    target = start_target(settlement, kind, key) if kind else None
    if disease is None or target is None:
        messages.error(request, _("Choose a disease.") if disease is None else
                       _("This start was not found. Search for it again, or leave it empty."))
        return _form(request, settlement, outbreak, {
            "name": post.get("name", ""), "disease": chosen, "kind": "", "key": "", "label": "", "settings": settings})
    outbreak.name = post.get("name", "").strip()[:100] or disease["name"]
    outbreak.disease = disease
    return _store(outbreak, settings, seed, kind, key, target)


def _store(outbreak, settings, seed, kind, key, target):
    outbreak.settings, outbreak.seed, outbreak.result = settings, seed, None
    set_start(outbreak, kind, key, target)
    if not outbreak.pk:
        outbreak.number = next_number(outbreak.settlement)
    outbreak.save()
    return redirect("world:outbreak_detail", pk=outbreak.settlement_id, number=outbreak.number)


def _cult_form(request, settlement, outbreak, values):
    """A cult's form: {"name", "cult", "kind", "key", "label", "settings"}."""
    settings, suggested = values["settings"], cults.suggested(settlement)
    return render(request, "world/cult_form.html", {
        "settlement": settlement, "outbreak": outbreak, "values": values, "people": has_people(settlement),
        "deities": Deity.objects.order_by("name"), "alignments": Alignment.choices, "weeks_most": cult_engine.WEEKS_MOST,
        "spread": _rows(CULT_SPREAD_FIELDS, settings["spread"], cult_engine.CLOSE_CIRCLES),
        "measures": _measure_rows(
            CULT_MEASURE_FIELDS, settings, suggested["measures"], _totals_of(settlement, CULT),
            {"sermons": _("There are none here, so it would change nothing.")} if cults.temples(settlement) == 0 else {}),
        "usual": {"cult": cult_engine.SPREAD}})


def _cult_save(request, settlement, outbreak):
    """Take over a cult's form. Returns a response: the outcome or the form."""
    post = request.POST
    cult = cults.clean_cult(post)
    settings = cults.clean_settings({
        "spread": {c: post.get(f"spread_{c}") for c in cult_engine.CIRCLES},
        "measures": {m: post.get(f"measure_{m}") for m in cult_engine.MEASURES},
        **{f: post.get(f) for f in ("weeks", "dc", "secrecy", "watch", "source_days", "source_people", "temples")}})
    _all_is_none(settings, _totals_of(settlement, CULT))
    kind, key = post.get("kind", ""), post.get("key", "")
    seed = outbreak.seed or generate_seed()
    if not kind:
        kind, key = cults.some_leader(settlement, cult, seed) or ("", "")
    target = start_target(settlement, kind, key, CULT) if kind else None
    if target is None:
        messages.error(request, _("This start was not found. Search for it again, or leave it empty."))
        return _cult_form(request, settlement, outbreak, {
            "name": post.get("name", ""), "cult": cult, "kind": "", "key": "", "label": "", "settings": settings})
    outbreak.name = post.get("name", "").strip()[:100] or (
        _("The cult of %(deity)s") % {"deity": cult["deity_name"]} if cult["deity"] else _("The cult"))
    outbreak.cult = cult
    return _store(outbreak, settings, seed, kind, key, target)


def _refused(request, settlement):
    """A redirect where no outbreak can be added, else None."""
    if not _possible(settlement):
        return redirect("world:outbreak_list", pk=settlement.pk)
    if settlement.outbreaks.count() >= OUTBREAKS_MOST:
        messages.error(request, _("A settlement has at most %(most)s outbreaks and cults. Delete one first.")
                       % {"most": OUTBREAKS_MOST})
        return redirect("world:outbreak_list", pk=settlement.pk)
    return None


def _given_start(request, settlement, what):
    """The start a link names: {"kind", "key", "label"}, empty if none."""
    kind, key = request.GET.get("kind", ""), request.GET.get("key", "")
    target = start_target(settlement, kind, key, what) if kind else None
    return {"kind": kind, "key": key, "label": target.label} if target else {"kind": "", "key": "", "label": ""}


@login_required
def cult_create(request, pk):
    settlement = _settlement(request, pk)
    refused = _refused(request, settlement)
    if refused:
        return refused
    outbreak = Outbreak(settlement=settlement, seed=0, what=CULT)
    if request.method == "POST":
        return _cult_save(request, settlement, outbreak)
    return _cult_form(request, settlement, outbreak, {
        "name": "", "cult": cults.clean_cult({}), "settings": cults.clean_settings(cults.suggested(settlement)),
        **_given_start(request, settlement, CULT)})


@login_required
def outbreak_create(request, pk):
    settlement = _settlement(request, pk)
    refused = _refused(request, settlement)
    if refused:
        return refused
    outbreak = Outbreak(settlement=settlement, seed=0)
    if request.method == "POST":
        return _save(request, settlement, outbreak)
    groups = disease_choices(request.user)
    first = groups[0][1][0] if groups else ("", "", {"infection": "contact"})
    return _form(request, settlement, outbreak, {
        "name": "", "disease": first[0], **_given_start(request, settlement, PLAGUE),
        "settings": clean_settings({"infection": first[2]["infection"], "measures": suggested_measures(settlement)})})


@login_required
def outbreak_edit(request, pk, number):
    settlement, outbreak = _outbreak(request, pk, number)
    if outbreak.applied:
        messages.error(request, OUTDATED)
        return redirect("world:outbreak_detail", pk=pk, number=number)
    if request.method == "POST":
        return (_cult_save if outbreak.what == CULT else _save)(request, settlement, outbreak)
    values = {"name": outbreak.name, "kind": "" if outbreak.lost else outbreak.kind,
              "key": "" if outbreak.lost else outbreak.key, "label": "" if outbreak.lost else outbreak.label}
    if outbreak.what == CULT:
        return _cult_form(request, settlement, outbreak, {
            **values, "cult": outbreak.cult, "settings": cults.clean_settings(outbreak.settings)})
    return _form(request, settlement, outbreak, {
        **values, "disease": "kept", "settings": clean_settings({**outbreak.settings, "infection": outbreak.disease["infection"]})})


@login_required
def start_search(request, pk):
    settlement = _settlement(request, pk)
    what = CULT if request.GET.get("what") == CULT else PLAGUE
    return JsonResponse({"found": search_starts(settlement, request.GET.get("q", "")[:80], what)})


def _day(request, found, default):
    value = request.GET.get("day", "")
    return min(found["days"], int(value)) if value.isascii() and value.isdigit() and len(value) < 6 else default


def _map(settlement, found):
    """The map's SVG and what its script colours: {"lots": {person index:
    building}, "sizes": {district: adults}}; None where there is no map."""
    from .townmap import district_rows, ensure_homes, ensure_map, render_svg, street_lookup

    data = ensure_map(settlement)
    homes = ensure_homes(settlement, data)
    districts = district_rows(settlement)
    if not homes and not districts:
        return None
    of_household = {household: i for i, home in homes.items() for household in home["h"]}
    lots = {}
    if of_household:
        caught = {event[0] for event in found["events"]}
        lots = {index: of_household[household] for index, household in Person.records.filter(settlement=settlement)
                .exclude(household=None).values_list("index", "household") if index in caught and household in of_household}
    return {"svg": render_svg(data, districts, street_lookup(settlement), homes, None, settlement.seed),
            "lots": lots, "sizes": {number: district.adults for number, district in districts.items()}}


@login_required
def outbreak_detail(request, pk, number):
    settlement, outbreak = _outbreak(request, pk, number)
    found = outcome(outbreak)
    if found is None:
        messages.error(request, _("“%(start)s”, where this outbreak started, is no longer there. Choose another start.")
                       % {"start": outbreak.label})
        return redirect("world:outbreak_edit", pk=pk, number=number)
    is_cult = outbreak.what == CULT
    rows = totals(found)
    # The infected, whatever their state; of a cult, members and fanatics.
    now = [sum(row[1 if is_cult else 0:3]) for row in rows]
    peak = now.index(max(now))
    day = _day(request, found, outbreak.applied.get("day", peak) if outbreak.applied else peak)
    picture = _map(settlement, found)
    target = start_target(settlement, outbreak.kind, outbreak.key) if not outbreak.lost else None
    other = applied_outbreak(settlement)
    lots = picture["lots"] if picture else {}
    return render(request, "world/outbreak_detail.html", {
        "settlement": settlement, "outbreak": outbreak, "is_cult": is_cult, "disease": outbreak.disease,
        "alignment": dict(Alignment.choices).get(outbreak.cult.get("alignment"), ""), "discovered": found.get("discovered"),
        "days": found["days"], "day": day, "peak": peak, "peak_count": now[peak], "last_count": now[-1],
        "people": found["people"], "caught": sum(rows[-1]), "target": target, "start_kind": START_KINDS.get(outbreak.kind, ""),
        "generated": has_people(settlement), "blocking": other if other and other.pk != outbreak.pk else None,
        "svg": picture["svg"] if picture else "",
        "states": _states(outbreak),
        "measures": _measures_taken(outbreak),
        "has_lots": bool(lots),
        "data": {"totals": rows, "states": STATES_OF[outbreak.what], "people": found["people"],
                 "districts": {str(n): days for n, days in found["districts"].items() if n is not None},
                 "sizes": picture["sizes"] if picture else {},
                 "events": [[lots[e[0]], STEPS_OF[outbreak.what](e)] for e in found["events"] if e[0] in lots]},
        **_people(settlement, found, day, request.GET)})


def _states(outbreak):
    return [(state, STATE_LABELS[state]) for state in STATES_OF[outbreak.what]]


def _people(settlement, found, day, query):
    """Those who have been reached by a day, a page of them."""
    rows = on_day(found, day)
    state = query.get("state", "")
    if state in STATES_OF[found["what"]]:
        rows = [row for row in rows if row[1] == state]
    page = Paginator(rows, 50).get_page(query.get("page"))
    wanted = {event[0] for event, _state in page} | {event[2] for event, _state in page}
    names = {p.index: p for p in Person.records.filter(settlement=settlement, index__in=wanted - {None}).select_related("district")}
    return {"list_day": day, "state": state, "page": page, "rows": [
        {"person": names.get(event[0]), "state": state, "state_label": STATE_LABELS[state], "caught": event[1],
         "source": names.get(event[2]), "where": CIRCLE_LABELS.get(event[3], "")} for event, state in page]}


@login_required
def outbreak_people(request, pk, number):
    """The list alone, for the script that follows the day's slider."""
    settlement, outbreak = _outbreak(request, pk, number)
    found = outcome(outbreak)
    if found is None:
        return JsonResponse({}, status=404)
    return render(request, "world/_outbreak_people.html", {
        "settlement": settlement, "outbreak": outbreak, "is_cult": outbreak.what == CULT, "states": _states(outbreak),
        **_people(settlement, found, _day(request, found, found["days"]), request.GET)})


@login_required
@require_POST
def outbreak_change(request, pk, number):
    """do: "apply" (with a day), "undo", "again" (another seed), "refresh"
    (the same seed with the people as they are now) or "delete"."""
    settlement, outbreak = _outbreak(request, pk, number)
    what = request.POST.get("do")
    back = redirect("world:outbreak_detail", pk=pk, number=number)
    if what == "undo":
        if undo(outbreak):
            messages.success(request, _("Everyone has the faith and alignment back that they had before, and the notes are gone.")
                             if outbreak.what == CULT else _("Everyone who died in this outbreak lives again, and the notes are gone."))
        return back
    if outbreak.applied:
        messages.error(request, OUTDATED)
        return back
    if what == "apply":
        value = request.POST.get("day", "")
        died = apply_day(outbreak, int(value)) if value.isascii() and value.isdigit() and len(value) < 6 else None
        if died is None:
            messages.error(request, _("That was not possible: another outbreak or cult is real at the moment."))
        elif not outbreak.applied:
            messages.info(request, _("It has reached nobody by then, so nothing was changed."))
        else:
            done = ngettext("%(count)s person has taken the cult's faith or alignment.",
                            "%(count)s people have taken the cult's faith or alignment.",
                            died) if outbreak.what == CULT else ngettext(
                "%(count)s person has died in the settlement.", "%(count)s people have died in the settlement.", died)
            messages.success(request, " ".join([done % {"count": died}, _(
                "Everyone it has reached has a note on their page. You can undo it here.")]))
        return redirect(f"{reverse('world:outbreak_detail', args=[pk, number])}?day={value}" if died is not None else back.url)
    if what in ("again", "refresh"):
        outbreak.result = None
        if what == "again":
            outbreak.seed = generate_seed()
        outbreak.save(update_fields=["result", "seed"])
        return back
    if what == "delete":
        outbreak.delete()
        messages.success(request, _("The cult was deleted.") if outbreak.what == CULT else _("The outbreak was deleted."))
    return redirect("world:outbreak_list", pk=pk)


# --- One's own diseases --------------------------------------------------------------------

class OwnDiseaseForm(forms.ModelForm):
    class Meta:
        model = OwnDisease
        fields = ["name", "description", "infection", "dc", "incubation", "damage", "saves_to_recover", "magical",
                  "contagious_early"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


def _disease_form(request, disease):
    form = OwnDiseaseForm(request.POST or None, instance=disease)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved. Outbreaks keep the numbers they were started with."))
        return redirect("rules:disease_list")
    return render(request, "world/disease_form.html", {"form": form, "disease": disease})


@login_required
def disease_create(request):
    return _disease_form(request, OwnDisease(owner=request.user))


@login_required
def disease_edit(request, disease_id):
    return _disease_form(request, get_object_or_404(OwnDisease, pk=disease_id, owner=request.user))


@login_required
@require_POST
def disease_delete(request, disease_id):
    get_object_or_404(OwnDisease, pk=disease_id, owner=request.user).delete()
    messages.success(request, _("The disease was deleted. Outbreaks keep the numbers they were started with."))
    return redirect("rules:disease_list")

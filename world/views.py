import zlib
from collections import Counter

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.core.cache import cache
from django.http import Http404, HttpResponse, JsonResponse
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.text import slugify
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.gzip import gzip_page
from django.views.decorators.http import require_POST

from engine.character_sheet import sheet_skill_rows
from engine.familiars import familiar_master
from engine.multiclass import class_totals
from engine.parameters import PARAMETERS, TAG_GROUPS
from rules.models import BusinessType, CharacterClass, ClassType, Deity, Domain, Feat, Race, Spell

from .forms import SettlementForm
from . import jobs
from .generation import GENERATION_LIMIT, GENERATION_MAX, GenerationError, generate_people, people_status
from .hooks import involved_in
from .library import saved_from
from .looks import appearance, has_looks, portrait_picture, portrait_svg
from .marks import business_mark_key, mark_count, page_marks
from .models import (
    AgeGroup, Business, MaritalStatus, MarkKind, Person, Presence, Settlement, Sex, StockEntry,
)
from engine.demographics import community_size
from engine.stock import SIZE_GP_LIMIT
from .character_description import character_description
from .business_looks import premises
from .organizations import rank_label
from .outbreaks import status_note
from .relationships import relationship_rows
from .schedules import person_day
from .secrets import can_have_secrets, ensure_secrets, secret_rows
from .sheet import casting_entries, character_sheet, equipment_summary, prepare, sheet_warnings
from .sheet_forms import MoveHouseholdForm
from .sheet_pdf import SheetMissing, render_sheet
from .couples import couple_stats
from .race_buildings import bouts_of_day, stage_of
from .previews import (
    business_rows, class_counts, faith_counts, highest_levels, holy_site_rows, race_counts, resource_summary,
    settlement_guilds,
)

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


def _columns(rows, count=3, minimum=6):
    """rows split into up to count runs of about equal length, top to
    bottom then left to right, for tables side by side; short lists stay
    one table."""
    rows = list(rows)
    count = max(1, min(count, len(rows) // minimum or 1))
    size = -(-len(rows) // count) if rows else 0
    return [rows[i:i + size] for i in range(0, len(rows), size)] if rows else []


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
    # Once generated: the highest-level resident of each class, to link to.
    best = {}
    for slug, index, level in (Person.objects.filter(settlement=settlement, character_class__isnull=False)
                               .order_by("-level", "index")
                               .values_list("character_class__slug", "index", "level")):
        best.setdefault(slug, (index + 1, level))
    for row in class_rows:
        if row["slug"] in best:
            row["top_number"], row["top_level"] = best[row["slug"]]

    # Races: the dominant race(s) take a share set by the homogeneity slider;
    # the other races share the rest (world/previews.py, engine/races.py).
    # Rare races (under 5%) may not exist at all; dominant races always do.
    race_names = dict(Race.objects.filter(is_active=True).values_list("slug", "name"))
    dominant = list(settlement.dominant_races.filter(is_active=True))
    counts, dominant_slugs = race_counts(settlement)
    race_rows = []
    races_absent = 0
    if counts:
        race_rows = _rows(counts, race_names)
        for row in race_rows:
            row["dominant"] = row["slug"] in dominant_slugs
        races_absent = len(race_names) - len(race_rows)
    # Settlements created before races existed have no dominant race, so they
    # keep the empty list and 0.

    # Deities: only some inhabitants follow one (world/previews.py).
    deity_names = dict(Deity.objects.values_list("slug", "name"))
    faiths = faith_counts(settlement)
    deity_counts, devout, patrons = faiths["counts"], faiths["devout"], faiths["patrons"]
    deity_weight_map, possible = faiths["weights"], faiths["possible"]
    deity_rows = _rows(deity_counts, deity_names)
    for row in deity_rows:
        row["patron"] = row["slug"] in patrons

    # Businesses: how many of each kind the population supports (engine/businesses.py).
    businesses, businesses_ruled_out = business_rows(settlement)
    # Holy sites grouped by deity: one short line per faith.
    holy_sites = holy_site_rows(settlement, deity_counts)
    holy_by_deity = {}
    for row in holy_sites:
        holy_by_deity.setdefault((row["deity_name"], row["deity"]), []).append(row)

    # Local resources, the top 10 needs and surplus, what it is known for.
    # Demand counts every business and holy site, as the generator does.
    type_counts = {}
    for row in businesses + holy_sites:
        type_counts[row["slug"]] = type_counts.get(row["slug"], 0) + row["count"]
    resources = resource_summary(settlement, type_counts)

    # The stored people: how many exist, and whether they still match the inputs.
    people_count = settlement.people.count()

    # Leading figures (importance 1) go at the top of the page.
    leaders = list(settlement.offices.filter(role__importance=1)
                   .select_related("role", "holder__character_class", "holder__profession")
                   .order_by("role__category", "role__name", "seat"))
    # Where they sit: the business types the leading figures work at that
    # this settlement has (holy sites have their own box), one line each with
    # the roles seated there.
    business_by_slug = {row["slug"]: row for row in businesses}
    seats = {}
    for office in leaders:
        for slug in office.role.businesses:
            if slug in business_by_slug:
                roles = seats.setdefault(slug, [])
                if office.role not in roles:
                    roles.append(office.role)
    leader_seats = sorted(((business_by_slug[slug], roles) for slug, roles in seats.items()),
                          key=lambda pair: pair[0]["name"])

    # Districts (world/districts.py): stored, remade when the inputs change
    # while there are no people.
    from .district_views import district_summary

    context = {
        "settlement": settlement,
        # Changes with every new drawing or edit, so the browser fetches the picture anew.
        "arms_version": zlib.crc32(repr(settlement.arms).encode()),
        "districts": district_summary(settlement),
        "leaders": leaders,
        "leader_columns": _columns(leaders, minimum=4),
        "leader_seats": leader_seats,
        "sliders": [(PARAMETERS[name], settlement.chosen_parameters[name], value)
                    for name, value in parameters.items()],
        "tag_groups": [(_(label), [_(text) for slug, text in group.items() if slug in tags])
                       for _key, (label, group) in TAG_GROUPS.items()],
        "race_rows": race_rows,
        "resources": resources,
        "business_rows": businesses,
        "business_columns": _columns(sorted(businesses, key=lambda row: row["name"])),
        "business_total": sum(row["count"] for row in businesses),
        "holy_site_rows": holy_sites,
        "holy_by_deity": sorted(holy_by_deity.items()),
        "holy_site_total": sum(row["count"] for row in holy_sites),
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
        "mark_count": mark_count(settlement),
        "organization_count": settlement.organizations.count(),
        "people_status": people_status(settlement, people_count),
        "generation_limit": GENERATION_MAX,
        "can_generate": bool(dominant_slugs) and population <= GENERATION_MAX,
        "in_background": jobs.in_background(settlement),
        "job": jobs.current_job(settlement) if jobs.in_background(settlement) else None,
    }
    return render(request, "world/settlement_detail.html", context)


# The sortable columns of the people list: the fields each one sorts by.
# Empty values (no class, no profession) come last either way.
PEOPLE_SORTS = {
    "name": ("given_name", "family_name"),
    "race": ("race__name",),
    "class": ("character_class__name", "level"),
    "level": ("level", "character_class__name"),
    "age": ("age",),
    "profession": ("profession__name",),
    "district": ("district__number",),
}


def sort_link(key, current):
    """The ?sort= value a column heading links to: ascending first, then the
    reverse when the column is already sorted ascending."""
    return f"-{key}" if current == key else key


# The filters of the people list (?race=dwarf, ?class=fighter, ...): the
# parameter, the field it filters, and how its value reads in the heading.
# "none" stands for an empty value (no deity, no class, no profession).
PEOPLE_FILTERS = {
    "race": ("race__slug", gettext_lazy("Race")),
    "class": ("character_class__slug", gettext_lazy("Class")),
    # ?classes=multi: people with more than one class (path_summary).
    "classes": ("class_levels", gettext_lazy("Classes")),
    "level": ("level", gettext_lazy("Level")),
    "age": ("age_group", gettext_lazy("Age group")),
    "sex": ("sex", gettext_lazy("Sex")),
    "marital": ("marital_status", gettext_lazy("Marital status")),
    "deity": ("deity__slug", gettext_lazy("Deity")),
    "profession": ("profession__slug", gettext_lazy("Profession")),
    "district": ("district__number", gettext_lazy("District")),
}


def people_filters(request):
    """The active filters of the people list: {parameter: value}."""
    return {key: request.GET[key] for key in PEOPLE_FILTERS if request.GET.get(key)}


def path_summary(settlement):
    """How many people have more than one class, and how many have levels in
    each prestige class: {"multiclass_count", "prestige_summary": [(slug,
    name, n)]}."""
    paths = settlement.people.filter(class_levels__icontains="}, {").values_list("class_levels", flat=True)
    prestige = dict(CharacterClass.objects.filter(class_type=ClassType.PRESTIGE).values_list("slug", "name"))
    counts = Counter()
    multiclass = 0
    for path in paths:
        if len(path) > 1:
            multiclass += 1
            counts.update({step["class"] for step in path if step["class"] in prestige})
    return {"multiclass_count": multiclass,
            "prestige_summary": sorted(((slug, prestige[slug], n) for slug, n in counts.items()),
                                       key=lambda row: (-row[2], row[1]))}


def prestige_slugs():
    return set(CharacterClass.objects.filter(class_type=ClassType.PRESTIGE).values_list("slug", flat=True))


def filter_people(people, filters):
    for key, value in filters.items():
        field = PEOPLE_FILTERS[key][0]
        if value == "none":
            people = people.filter(**{field.split("__")[0] + "__isnull": True})
        elif key in ("level", "district"):
            people = people.filter(**{field: int(value)}) if value.isdigit() else people.none()
        elif key == "classes":
            people = people.filter(class_levels__icontains="}, {") if value == "multi" else people.none()
        elif key == "class" and value in prestige_slugs():
            # A prestige class is never the starting class: look in the paths.
            people = people.filter(class_levels__icontains=f'"class": "{value}"')
        else:
            people = people.filter(**{field: value})
    return people


def filter_labels(settlement, filters):
    """How the active filters read: [(label, value name)]."""
    names = {
        "race": dict(Race.objects.values_list("slug", "name")),
        "class": dict(CharacterClass.objects.values_list("slug", "name")),
        "deity": dict(Deity.objects.values_list("slug", "name")),
        "profession": dict(settlement.people.exclude(profession=None).values_list(
            "profession__slug", "profession__name")),
        "age": dict(AgeGroup.choices), "sex": dict(Sex.choices),
        "marital": dict(MaritalStatus.choices),
        "district": {str(n): name for n, name in settlement.districts.values_list("number", "name")},
        "classes": {"multi": _("More than one class")},
    }
    labels = []
    for key, value in filters.items():
        if value == "none":
            shown = "—"
        else:
            shown = names.get(key, {}).get(value, value)
        labels.append((PEOPLE_FILTERS[key][1], shown))
    return labels


@login_required
def person_list(request, pk):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)

    # Fifty people per page, sorted by a column of the table (?sort=age,
    # ?sort=-age for the reverse). get_page never crashes: a bad or too large
    # page number gives the first or last page; an unknown sort is ignored.
    sort = request.GET.get("sort", "")
    if sort.lstrip("-") not in PEOPLE_SORTS:
        sort = ""
    filters = people_filters(request)
    people = filter_people(
        settlement.people.select_related("race", "character_class", "profession", "district"), filters)
    if sort:
        descending = sort.startswith("-")
        order = [F(field).desc(nulls_last=True) if descending else F(field).asc(nulls_last=True)
                 for field in PEOPLE_SORTS[sort.lstrip("-")]]
        people = people.order_by(*order, "index")
    page = Paginator(people, PEOPLE_PER_PAGE).get_page(request.GET.get("page"))
    # The filters stay on when sorting and turning pages.
    filter_query = urlencode(filters)

    def counted(*fields):
        """(values..., number of people) rows. order_by() clears the default
        ordering, so the database groups the rows cleanly."""
        return settlement.people.order_by().values_list(*fields).annotate(n=Count("id"))

    def by_name(rows):
        """(slug, name, n) rows, biggest first; an empty value is a dash
        and filters by "none"."""
        return sorted(((slug or "none", name or "—", n) for slug, name, n in rows),
                      key=lambda row: (-row[2], row[1]))

    age_counts = dict(counted("age_group"))
    sex_counts = dict(counted("sex"))
    marital_counts = dict(counted("marital_status"))

    context = {
        "settlement": settlement,
        "page": page,
        "sort": sort,
        # The adults counted in the summary: the base of its percentages.
        "people_total": sum(sex_counts.values()),
        "filter_query": filter_query,
        "filter_labels": filter_labels(settlement, filters),
        "has_districts": settlement.districts.exists(),
        "columns": [(key, label, sort_link(key, sort)) for key, label in (
            ("name", _("Name")), ("race", _("Race")), ("class", _("Class")),
            ("level", _("Level")), ("age", _("Age")), ("profession", _("Profession")))]
            + ([("district", _("District"), sort_link("district", sort))] if settlement.districts.exists() else []),
        "race_summary": by_name(counted("race__slug", "race__name")),
        # People generated before classes existed have no class: shown as a dash.
        "class_summary": by_name(counted("character_class__slug", "character_class__name")),
        **path_summary(settlement),
        "level_summary": sorted(counted("level")),
        "age_summary": [(value, label, age_counts.get(value, 0))
                        for value, label in AgeGroup.choices if value != AgeGroup.CHILD],
        "sex_summary": [(value, label, sex_counts.get(value, 0)) for value, label in Sex.choices],
        "marital_summary": [(value, label, marital_counts.get(value, 0))
                            for value, label in MaritalStatus.choices],
        "couple_stats": couple_stats(settlement),
        "work_stats": work_stats(settlement),
        "family_stats": family_stats(settlement),
    }
    return render(request, "world/person_list.html", context)


def family_stats(settlement):
    """The families of a settlement (engine/families.py): who lives here, who
    has parents here, and the light records that complete the trees."""
    records = Person.records.filter(settlement=settlement)
    presence = dict(records.order_by().values_list("presence").annotate(n=Count("id")))
    residents = settlement.people
    with_parent = residents.filter(
        Q(mother__presence=Presence.RESIDENT) | Q(father__presence=Presence.RESIDENT)).count()
    return {
        "residents": presence.get(Presence.RESIDENT, 0),
        "children": presence.get(Presence.CHILD, 0),
        "away": presence.get(Presence.AWAY, 0),
        "deceased": presence.get(Presence.DECEASED, 0),
        "with_parent_here": with_parent,
        "newcomers": presence.get(Presence.RESIDENT, 0) - with_parent,
    }


def life_status(person):
    """A short text on where a person is: "lives here, 34", "died aged 61, 12 years ago"."""
    if person.presence == Presence.DECEASED:
        return _("died aged %(age)s, %(years)s years ago") % {
            "age": person.age, "years": person.died_years_ago or 0}
    if person.presence == Presence.AWAY:
        return _("lives elsewhere, %(age)s") % {"age": person.age}
    if person.presence == Presence.CHILD:
        return _("child, %(age)s") % {"age": person.age}
    return _("lives here, %(age)s") % {"age": person.age}


RELATIONS = {
    # relation: (female, male)
    "parent": (gettext_lazy("Mother"), gettext_lazy("Father")),
    "grandparent": (gettext_lazy("Grandmother"), gettext_lazy("Grandfather")),
    "sibling": (gettext_lazy("Sister"), gettext_lazy("Brother")),
    "half-sibling": (gettext_lazy("Half-sister"), gettext_lazy("Half-brother")),
    "child": (gettext_lazy("Daughter"), gettext_lazy("Son")),
    "grandchild": (gettext_lazy("Granddaughter"), gettext_lazy("Grandson")),
    "spouse": (gettext_lazy("Wife"), gettext_lazy("Husband")),
    "late spouse": (gettext_lazy("Late wife"), gettext_lazy("Late husband")),
}


def _relative(relation, person):
    female, male = RELATIONS[relation]
    return {"relation": female if person.sex == Sex.FEMALE else male,
            "person": person, "status": life_status(person)}


@login_required
def person_detail(request, pk, number):
    """One person: character, job, faith, skills and family tree. Works for
    light records (children, relatives elsewhere, the dead) too."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    records = Person.records.filter(settlement=settlement).select_related("race")
    person = get_object_or_404(
        records.select_related(
            "character_class", "profession", "deity", "partner", "mother", "father",
            "workplace__business_type", "workplace__deity", "district__district_type", "personality"),
        index=number - 1,
    )
    person.settlement = settlement
    prepare(person)
    if can_have_secrets(person):
        ensure_secrets(person)

    family = []
    parents = [parent for parent in (person.mother, person.father) if parent]
    family += [_relative("parent", parent) for parent in parents]
    grand_ids = [i for parent in parents for i in (parent.mother_id, parent.father_id) if i]
    family += [_relative("grandparent", p) for p in records.filter(pk__in=grand_ids)
               .order_by("-age")]
    if person.partner:
        relation = "late spouse" if person.partner.is_deceased else "spouse"
        if person.marital_status == MaritalStatus.COURTING:
            family.append({"relation": _("Courting"), "person": person.partner,
                           "status": life_status(person.partner)})
        else:
            family.append(_relative(relation, person.partner))
    shared = Q()
    if person.mother_id:
        shared |= Q(mother_id=person.mother_id)
    if person.father_id:
        shared |= Q(father_id=person.father_id)
    if shared:
        for sibling in records.filter(shared).exclude(pk=person.pk).order_by("index"):
            full = sibling.mother_id == person.mother_id and sibling.father_id == person.father_id
            family.append(_relative("sibling" if full else "half-sibling", sibling))
    children = list(records.filter(Q(mother=person) | Q(father=person)).order_by("index"))
    family += [_relative("child", child) for child in children]
    family += [_relative("grandchild", grandchild) for grandchild in records.filter(
        Q(mother__in=children) | Q(father__in=children)).order_by("index")]

    # The others under the same roof: children and inhabitants alike.
    household = list(records.filter(household=person.household).exclude(pk=person.pk).order_by("index")
                     ) if person.household else []

    sheet = character_sheet(person)
    castings = []
    if sheet:
        sheet["sheet_skills"] = sheet_skill_rows(sheet["skills"])
        # One spells section per casting class (a multiclass person may have two).
        by_list = {cls.spellcasting.get("list"): cls for cls, _levels in person.class_steps
                   if cls.spellcasting}
        tables = [sheet.get("spells")] + sheet.get("more_spells", [])
        castings = [{"magic": magic_view(entry), "table": table, "class": by_list.get(entry["list"])}
                    for entry, table in zip(casting_entries(person.spellcasting), tables)]

    offices = list(person.offices.select_related("role", "guild").order_by("role__name", "seat"))
    relationships = relationship_rows(person) if person.is_resident else []
    return render(request, "world/person_detail.html", {
        "settlement": settlement, "person": person, "family": family, "household": household,
        "character": character_description(person, relationships, offices),
        "looks": appearance(person),
        "move_form": MoveHouseholdForm(settlement=settlement, initial={"district": person.district_id})
        if person.household and person.district_id else None,
        "sheet": sheet, "status": life_status(person),
        "could_have_familiar": bool(person.is_resident and person.character_class
                                    and familiar_master(class_totals(person.class_path))),
        "offices": offices,
        "former_offices": person.former_offices.select_related("role", "guild").order_by("role__name"),
        "feats": feat_rows(person.feats or [], person.race),
        "magic": magic_view(person.spellcasting or {}),
        "castings": castings,
        "warnings": sheet_warnings(person),
        "equipment": equipment_summary(person) if person.is_resident else None,
        **page_marks(settlement, MarkKind.PERSON, str(person.number)),
        "hooks": involved_in(settlement, MarkKind.PERSON, str(person.number)),
        "outbreak_note": status_note(person),
        "organization_rank": rank_label(person.organization_rank) if person.organization_id else "",
        "outbreak_start": person.presence in (Presence.RESIDENT, Presence.CHILD), "cult_start": person.is_resident,
        "saving": {"url": reverse("world:person_save", args=[settlement.pk, person.number]),
                   "on": saved_from(settlement, MarkKind.PERSON, str(person.number)).exists()}
        if person.is_resident and sheet else None,
        "relationships": relationships,
        "secrets": secret_rows(person) if can_have_secrets(person) else None,
        "day": person_day(person),
    })


@login_required
@require_POST
def person_portrait(request, pk, number):
    """Have the portrait drawn (on=1) or put the placeholder back (on=0)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(Person.objects.select_related("race", "settlement"), settlement=settlement, index=number - 1)
    if has_looks(person):
        Person.objects.filter(pk=person.pk).update(has_portrait=request.POST.get("on") != "0")
    return redirect("world:person_detail", pk=settlement.pk, number=number)


@login_required
@gzip_page  # a picture holds no secrets, so compressing it is safe (unlike pages with a CSRF token)
def person_portrait_svg(request, pk, number):
    """The portrait as an SVG picture, drawn when asked for; compressed to
    about a quarter for browsers that accept it."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(Person.objects.select_related("race", "settlement", "profession", "character_class"),
                               settlement=settlement, index=number - 1, has_portrait=True)
    person.settlement = settlement
    prepare(person)  # for what they own: it decides the clothes
    picture = portrait_svg(person)
    if picture is None:
        raise Http404("This person has no portrait.")
    return HttpResponse(picture, content_type="image/svg+xml")


@login_required
def person_sheet_pdf(request, pk, number):
    """The person as a filled-in D&D 3.5 character record sheet (PDF)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(
        Person.objects.select_related("race", "character_class", "deity"),
        settlement=settlement, index=number - 1)
    person.settlement = settlement
    prepare(person)
    sheet = character_sheet(person)
    if sheet is None:
        raise Http404("This person has no character sheet.")
    try:
        data = render_sheet(person, sheet, feat_rows(person.feats or [], person.race),
                            magic_view(person.spellcasting or {}), equipment_summary(person),
                            settlement.name, appearance(person), portrait_picture(person))
    except SheetMissing as missing:
        return render(request, "world/sheet_missing.html",
                      {"settlement": settlement, "person": person, "path": str(missing)}, status=503)
    response = HttpResponse(data, content_type="application/pdf")
    filename = slugify(person.full_name or f"person-{person.number}") or "character"
    response["Content-Disposition"] = f'attachment; filename="{filename}-character-sheet.pdf"'
    return response


# How a feat was gained, as shown on the person page.
# Where a feat came from, as the sheet says it.
FEAT_SOURCES = {
    "level": gettext_lazy("general feat"),
    "race": gettext_lazy("racial bonus feat"),
    "class": gettext_lazy("granted by the class"),
    "class bonus": gettext_lazy("class bonus feat"),
    "combat style": gettext_lazy("combat style"),
    "fighter bonus": gettext_lazy("fighter bonus feat"),
    "wizard bonus": gettext_lazy("wizard bonus feat"),
    "manual": gettext_lazy("added by hand"),
}


# Racial traits that are feats in the SRD (an elf's Martial Weapon
# Proficiency with four weapons): shown with the feats, never stored with
# them, so they count toward no feat total and change no warning.
RACIAL_FEATS = {
    "elf-weapon-proficiency": ("martial-weapon-proficiency",
                               ("longsword", "rapier", "longbow (and composite)", "shortbow (and composite)")),
}


def feat_rows(feats, race=None):
    """A person's feats with their rules entry: [{"feat", "slug", "choice",
    "source", "level"}], by the level they were gained at. "choice" is what a
    feat is taken for (Weapon Focus: a weapon; Skill Focus: a skill; Spell
    Focus: a school); most feats have none. People generated before levels
    were stored have no level. race: the person's race, whose bonus feats
    from its traits (RACIAL_FEATS) come first."""
    feats = list(feats)
    if race is not None:
        taken = {(f["slug"], f.get("choice") or "") for f in feats}
        for trait in race.traits.all():
            slug, choices = RACIAL_FEATS.get(trait.slug, (None, ()))
            feats = [{"slug": slug, "choice": choice, "source": "race", "level": 1}
                     for choice in choices if (slug, choice) not in taken] + feats
    known = {feat.slug: feat for feat in Feat.objects.filter(slug__in={f["slug"] for f in feats})}
    return [
        {"feat": known.get(f["slug"]), "slug": f["slug"], "choice": f.get("choice") or "",
         "source": FEAT_SOURCES.get(f.get("source"), f.get("source", "")),
         "level": f.get("level")}
        for f in sorted(feats, key=lambda f: f.get("level") or 0)
    ]


def magic_view(spellcasting):
    """A person's spellcasting with spells and domains looked up, or None."""
    if not spellcasting:
        return None
    lists = {key: spellcasting.get(key) or {} for key in ("known", "spellbook")}
    slugs = {slug for book in lists.values() for spells in book.values() for slug in spells}
    spells = {spell.slug: spell for spell in Spell.objects.filter(slug__in=slugs)}

    def by_level(book):
        return [(int(level), [spells[s] for s in book[level] if s in spells])
                for level in sorted(book, key=int)]

    domains = Domain.objects.filter(slug__in=spellcasting.get("domains") or ())
    return {
        **spellcasting,
        "known": by_level(lists["known"]),
        "spellbook": by_level(lists["spellbook"]),
        "domains": list(domains),
        "has_domain_slots": any(row.get("domain") for row in spellcasting.get("per_day", ())),
    }


def work_stats(settlement):
    """How the people of a settlement earn their living (engine/employment.py)."""
    people = settlement.people
    at_business = people.filter(workplace__isnull=False).count()
    return {
        "businesses": settlement.businesses.count(),
        "at_business": at_business,
        "owners": settlement.businesses.filter(owner__isnull=False).count(),
        "country": people.filter(workplace__isnull=True, profession__isnull=False).count(),
        "none": people.filter(profession__isnull=True).count(),
    }


@login_required
def business_list(request, pk):
    """The generated businesses of a settlement, with owner and staff;
    ?type=<business type> and ?deity=<deity> show only those."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    businesses = (
        settlement.businesses.select_related("business_type", "deity", "owner__profession", "district", "street")
        .annotate(staff_count=Count("staff"))
        # An aggregate drops the model's default ordering; pagination needs one.
        .order_by("business_type__name", "number")
    )
    filters = {key: request.GET[key] for key in ("type", "deity", "district") if request.GET.get(key)}
    labels = []
    if "district" in filters:
        district = (settlement.districts.filter(number=filters["district"]).first()
                    if filters["district"].isdigit() else None)
        businesses = businesses.filter(district=district) if district else businesses.none()
        labels.append((_("District"), district.name if district else filters["district"]))
    if "type" in filters:
        businesses = businesses.filter(business_type__slug=filters["type"])
        business_type = BusinessType.objects.filter(slug=filters["type"]).first()
        labels.append((_("Business"), business_type.name if business_type else filters["type"]))
    if "deity" in filters:
        businesses = businesses.filter(deity__slug=filters["deity"])
        deity = Deity.objects.filter(slug=filters["deity"]).first()
        labels.append((_("Deity"), deity.name if deity else filters["deity"]))
    page = Paginator(businesses, PEOPLE_PER_PAGE).get_page(request.GET.get("page"))
    # The staff of the businesses on this page, in one query.
    staff = {}
    for person in Person.objects.filter(workplace__in=page.object_list).select_related(
            "profession", "character_class").order_by("index"):
        staff.setdefault(person.workplace_id, []).append(person)
    rows = [(business, staff.get(business.pk, [])) for business in page.object_list]
    return render(request, "world/business_list.html", {
        "settlement": settlement, "page": page, "rows": rows,
        "filter_labels": labels, "filter_query": urlencode(filters),
    })


@login_required
def business_detail(request, pk, business_id):
    """One business: its kind, owner, staff and deity."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    business = get_object_or_404(
        Business.objects.select_related("business_type", "deity", "owner__profession", "district__district_type",
                                        "street"),
        pk=business_id, settlement=settlement)
    staff = (Person.objects.filter(workplace=business)
             .select_related("profession", "character_class", "race").order_by("index"))
    # The stock by kind: goods, food and drink, magic, services.
    labels = dict(StockEntry.Kind.choices)
    sections = {}
    for entry in business.stock.select_related("item"):
        sections.setdefault(entry.kind, []).append(entry)
    stock = [(labels.get(kind, kind), sections[kind]) for kind in StockEntry.Kind.values if kind in sections]
    day = request.GET.get("day", "")
    day = int(day) if day.isascii() and day.isdigit() and len(day) < 7 else 0
    guild, guild_office = settlement_guilds(settlement).get(business.business_type.slug, (None, None))
    return render(request, "world/business_detail.html", {
        "settlement": settlement, "business": business, "staff": staff, "stock": stock,
        "guild": guild, "guild_office": guild_office, "premises": premises(business),
        "stage": stage_of(business), "bouts": bouts_of_day(business, day), "bout_day": day,
        "organizations": list(business.organizations.all()),
        **page_marks(settlement, MarkKind.BUSINESS, business_mark_key(business)),
        "hooks": involved_in(settlement, MarkKind.BUSINESS, business_mark_key(business)),
        "outbreak_start": True, "cult_start": True,
        "saving": {"url": reverse("world:business_save", args=[settlement.pk, business.pk]),
                   "on": saved_from(settlement, MarkKind.BUSINESS, business_mark_key(business)).exists()},
        "gp_limit": SIZE_GP_LIMIT[community_size(settlement.population)],
    })


@login_required
@require_POST  # a plain GET gets "405 method not allowed": generating changes data
def people_generate(request, pk):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    # Hand edits are lost when the people are generated again: ask first.
    edited_people = Person.records.filter(settlement=settlement, edited=True).count()
    edited_businesses = settlement.businesses.filter(edited=True).count()
    edited_offices = settlement.offices.filter(edited=True).count()
    background = request.headers.get("X-Generate-Progress") == "1"  # the progress view
    if (edited_people or edited_businesses or edited_offices) and request.POST.get("confirm") != "yes":
        if background:
            return JsonResponse({"confirm": True})
        return render(request, "world/generate_confirm.html", {
            "settlement": settlement, "edited_people": edited_people,
            "edited_businesses": edited_businesses, "edited_offices": edited_offices,
            "marks": mark_count(settlement),
        })
    if settlement.population > GENERATION_MAX:
        messages.error(request, _("Settlements above %(limit)s inhabitants cannot be generated yet.")
                       % {"limit": GENERATION_MAX})
        target = reverse("world:settlement_detail", args=[settlement.pk])
        return JsonResponse({"redirect": target}) if background else redirect(target)
    if jobs.in_background(settlement):
        # A large city: made in the background (world/jobs.py); this page
        # and the settlement's page follow its progress.
        jobs.start(settlement)
        if background:
            return JsonResponse({"job": True})
        messages.info(request, _("The people are being generated in the background. You can close this page "
                                 "and come back later."))
        return redirect("world:settlement_detail", pk=settlement.pk)
    key = _progress_key(settlement)

    def progress(share, text):
        cache.set(key, {"share": share, "text": text}, PROGRESS_SECONDS)

    try:
        count = generate_people(settlement, progress=progress)
    except GenerationError as error:
        cache.delete(key)
        messages.error(request, str(error))
        target = reverse("world:settlement_detail", args=[settlement.pk])
    else:
        messages.success(request, _("%(count)s people generated.") % {"count": count})
        target = reverse("world:person_list", args=[settlement.pk])
    if background:
        return JsonResponse({"redirect": target})
    return redirect(target)


# How long a progress report is kept (seconds): a little longer than the
# largest settlement takes.
PROGRESS_SECONDS = 600


def _progress_key(settlement):
    return jobs.progress_key(settlement.pk)


@login_required
def people_generate_progress(request, pk):
    """How far generating the people has come, for the progress view
    (static/js/generate_progress.js): {"share": 0..1, "text": "..."}.
    Kept in Django's cache, which the requests share within one server
    process (the default local-memory cache)."""
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    if jobs.in_background(settlement):
        # A background job: its status too, and where to go when it is done.
        answer = jobs.state(settlement)
        if answer["status"] == "done":
            answer["redirect"] = reverse("world:person_list", args=[settlement.pk])
        return JsonResponse(answer)
    return JsonResponse(cache.get(_progress_key(settlement)) or {"share": 0, "text": ""})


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
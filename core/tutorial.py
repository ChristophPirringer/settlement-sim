"""The tutorial: its chapters and the screenshots they show.

Each chapter is a template in core/templates/core/tutorial/ named after its
slug; its screenshots are the SHOTS whose names start with the slug, their
numbers running on through the chapter. They are taken from the site by
`manage.py tutorial_shots` (SHOTS below says what to take and where the
numbered marks go) and stored in static/tutorial/: the images and
shots.json with the marks' positions, in percent of the image, so the
numbers stay on their element whenever the pictures are taken again.
"""
import json
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils.translation import gettext_lazy as _

SHOT_DIR = Path(settings.BASE_DIR) / "static" / "tutorial"

# (slug, title, group, what it is about, superadmins only), in reading order.
CHAPTERS = (
    ("new-settlement", _("A new settlement"), _("Getting started"),
     _("The form every town starts from: its size, its people, its land and what it is known for."), False),
    ("spells", _("Spells"), _("The rules"),
     _("Finding a spell, and seeing it worked out for any caster level."), False),
)
GROUPS = (_("Getting started"), _("The rules"))

# {name: what to take}. path: the page; clip: CSS selectors whose boxes
# together are the picture (most: its greatest height in CSS pixels);
# prepare: JavaScript run first; marks: (number, selector, closest or "",
# side), the mark drawn "before" the element's first line, "after" it,
# "above" it, inside its right "end" or on its "center"; "dt::text=Range" is the first dt whose text starts with
# Range. as: "member" (the default) or "superadmin", whose view it shows;
# width: the browser window's width (1280 unless given), narrower for pages
# whose content is narrow, so the picture is not mostly empty.
# An example town in the form, the same on every run.
FILL = ("var set = function (name, value) { var el = document.querySelector('[name=' + name + ']');"
        " el.value = value; el.dispatchEvent(new Event('input')); };"
        "set('name', 'Millbrook'); set('population', '2400'); set('seed', '20261218');"
        "set('param_wealth', '60'); set('param_religiosity', '65'); set('param_isolation', '35');"
        "document.querySelector('input[name=tags_terrain][value=forest]').click();"
        "document.querySelector('input[name=tags_water][value=river]').click();"
        "document.querySelector('input[name=tags_conditions][value=trade-route]').click();")

# What the camera does in its copy of the example town before taking the
# shots, as a user would (core/management/commands/tutorial_shots.mjs):
# each step opens its page and runs its script, which may send a form.
SETUP = [
    {"path": "/settlements/{town}/people/{person}/",
     "run": "document.querySelector('.portrait-empty button').click();"},
    {"path": "/settlements/{town}/people/{person}/",
     "run": "document.querySelector('.mark-line form button').click();"},
    {"path": "/settlements/{town}/people/{person}/",
     "run": "document.querySelectorAll('.mark-line form')[1].querySelector('button').click();"},
    {"path": "/settlements/{town}/people/{person}/",
     "run": "var box = document.querySelector('textarea[name=text]');"
            "box.value = 'Owes the innkeeper of the Dun Magpie three silver. Ask her about the missing spellbook.';"
            "box.form.submit();"},
    {"path": "/settlements/{town}/businesses/{business}/",
     "run": "document.querySelector('.mark-line form button').click();"},
    {"path": "/settlements/{town}/hooks/"},
    {"path": "/settlements/{town}/outbreaks/new/",
     "run": "var form = document.querySelector('input[name=name]').form;"
            "form.querySelector('input[name=name]').value = 'The river fever'; form.submit();"},
]

SHOTS = {
    "survey-settlement": {"path": "/settlements/{town}/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-people": {"path": "/settlements/{town}/people/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-person": {"path": "/settlements/{town}/people/{person}/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-businesses": {"path": "/settlements/{town}/businesses/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-business": {"path": "/settlements/{town}/businesses/{business}/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-districts": {"path": "/settlements/{town}/districts/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-district": {"path": "/settlements/{town}/districts/{district}/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-map": {"path": "/settlements/{town}/map/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-roles": {"path": "/settlements/{town}/roles/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-orgs": {"path": "/settlements/{town}/organizations/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-org": {"path": "/settlements/{town}/organizations/{organization}/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-hooks": {"path": "/settlements/{town}/hooks/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-rumours": {"path": "/settlements/{town}/hooks/rumours/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-outbreaks": {"path": "/settlements/{town}/outbreaks/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-outbreak": {"path": "/settlements/{town}/outbreaks/1/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-marks": {"path": "/settlements/{town}/bookmarks/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-library": {"path": "/settlements/library/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-list": {"path": "/settlements/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-races": {"path": "/rules/races/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-class": {"path": "/rules/classes/wizard/", "clip": ["main"], "most": 2600, "marks": []},
    "survey-editor": {"path": "/rules/editor/", "clip": ["main"], "most": 2600, "marks": [], "as": "superadmin"},
    "survey-editor-form": {"path": "/rules/editor/spells/1/", "clip": ["main"], "most": 2600, "marks": [], "as": "superadmin"},
    "survey-person-edit": {"path": "/settlements/{town}/people/{person}/edit/", "clip": ["main"], "most": 2600, "marks": []},

    "new-settlement-basics": {
        "width": 800,
        "path": "/settlements/new/",
        "prepare": FILL,
        "clip": ["main h1", "#id_dominant_races"],
        "marks": [
            (1, "#id_name", ".field", "before"),
            (2, "#id_population", ".field", "before"),
            (3, "#id_seed", ".field", "before"),
            (4, "#id_dominant_races", ".field", "before"),
        ],
    },
    "new-settlement-character": {
        "width": 800,
        "path": "/settlements/new/",
        "prepare": FILL,
        "clip": ["main form > h2:nth-of-type(1)", "#id_param_isolation"],
        "marks": [
            (1, "#id_param_wealth", ".field", "before"),
            (2, "#id_param_militarization", ".field", "before"),
            (3, "#id_param_magic", ".field", "before"),
            (4, "#id_param_homogeneity", ".field", "before"),
            (5, "#id_param_isolation", ".field", "before"),
        ],
    },
    "new-settlement-land": {
        "width": 800,
        "path": "/settlements/new/",
        "prepare": FILL,
        "clip": ["main form > h2:nth-of-type(2)", "#id_tags_conditions"],
        "marks": [
            (1, "#id_tags_climate", ".field", "before"),
            (2, "#id_tags_terrain", ".field", "before"),
            (3, "#id_tags_water", ".field", "before"),
            (4, "#id_tags_conditions", ".field", "before"),
        ],
    },
    "new-settlement-finish": {
        "width": 800,
        "path": "/settlements/new/",
        "prepare": FILL,
        "clip": ["main form > h2:nth-of-type(3)", "main form .actions"],
        "marks": [
            (1, "#id_layout_walls", ".field", "before"),
            (2, "#id_resources_only", ".field", "before"),
            (3, "#id_criminal_groups", ".field", "before"),
            (4, ".resource-picker summary", "", "before"),
            (5, "main form .actions button", "", "before"),
        ],
    },
    "spells-list": {
        "width": 1000,
        "path": "/rules/spells/?list=wizard&level=3",
        "prepare": "document.documentElement.classList.remove('side-nav-closed');",
        "clip": ["#side-nav", "main h1", "main table tbody tr:nth-child(6)"],
        "most": 560,
        "marks": [
            (1, "#side-nav a[href$='/rules/spells/']", "", "end"),
            (2, "main .filters input[name=q]", "label", "above"),
            (3, "main .filters select[name=list]", "label", "above"),
            (4, "main .filters select[name=level]", "label", "above"),
            (5, "main .filters select[name=school]", "label", "above"),
            (6, "main table tbody tr:nth-child(2) a", "", "after"),
            (7, "main table thead th:nth-child(3)", "", "above"),
        ],
    },
    "spells-detail": {
        "width": 800,
        "path": "/rules/spells/fireball/?level=7",
        "prepare": "document.querySelector('main .facts .d20-button').click();",
        "clip": ["main h1", "main .facts"],
        "marks": [
            (1, "main .spell-level-box label", "", "before"),
            (2, "main .facts dd a", "", "before"),
            (3, "main .facts dt::text=Range", "", "before"),
            (4, "main .facts dt::text=Saving throw", "", "before"),
            (5, "main .facts dt::text=Rolls", "", "before"),
            (6, "main .facts dd .d20-button", "", "above"),
        ],
    },
}


def chapters_for(user):
    """[(slug, title, group, about)] of the chapters this user may read."""
    return [(slug, title, group, about) for slug, title, group, about, superadmin in CHAPTERS
            if user.is_superuser or not superadmin]


def chapter(slug, user):
    """(slug, title, group, about) of one chapter, or None if there is no such
    chapter or it is not for this user."""
    return next((row for row in chapters_for(user) if row[0] == slug), None)


def shots(slug):
    """The chapter's screenshots from static/tutorial/shots.json: {name with
    "_" for "-": {"image", "width", "height", "first", "marks": [(number,
    left %, top %)]}}. A chapter's shots are those whose name starts with its
    slug, in the order of SHOTS; their numbers run on from one to the next
    ("first" is a shot's first number). Empty if they were never taken."""
    try:
        taken = json.loads((SHOT_DIR / "shots.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    found, count = {}, 0
    for name in SHOTS:
        if not name.startswith(slug + "-") or name not in taken:
            continue
        shot = dict(taken[name])
        shot["first"] = count + 1
        shot["marks"] = [(count + number, left, top) for number, left, top in shot["marks"]]
        count += len(shot["marks"])
        found[name.replace("-", "_")] = shot
    return found


# The example town: every user who opens it gets their own copy of this one
# town, so the chapters and the screenshots show the same place. A small
# city, so that it has guilds, temples, a watch and criminal organizations.
EXAMPLE = {"name": "Millbrook", "population": 6000, "seed": 20261218, "races": ["human"],
           "parameters": {"wealth": 60, "religiosity": 65, "isolation": 35},
           "tags": ["temperate", "forest", "river", "trade-route"], "criminal_groups": True}


def example_town(user, make=True):
    """The user's copy of the example town, made with its people if they
    have none yet (and make); None otherwise."""
    from rules.models import Race
    from world.generation import generate_people
    from world.models import Settlement

    town = Settlement.objects.filter(owner=user, example=True).first()
    if town or not make:
        return town
    with transaction.atomic():
        town = Settlement.objects.create(
            owner=user, example=True, name=EXAMPLE["name"], population=EXAMPLE["population"], seed=EXAMPLE["seed"],
            parameters=EXAMPLE["parameters"], tags=EXAMPLE["tags"], criminal_groups=EXAMPLE["criminal_groups"])
        town.dominant_races.set(Race.objects.filter(slug__in=EXAMPLE["races"]))
        generate_people(town)
    return town


def example_person(town):
    """The character the chapters show: the highest-level married wizard
    (in the example town a 5th-level wizard with an office)."""
    from world.models import Person
    return (Person.objects.filter(settlement=town, presence="resident", character_class__slug="wizard",
                                  partner__isnull=False).order_by("-level", "index").first()
            or Person.objects.filter(settlement=town, presence="resident").order_by("index").first())


def example_business(town):
    """The business the chapters show: the inn with the most staff."""
    from django.db.models import Count
    from world.models import Business
    found = (Business.objects.filter(settlement=town, business_type__name__iexact="inns")
             .annotate(staff_count=Count("staff")).order_by("-staff_count", "number").first())
    return found or Business.objects.filter(settlement=town).order_by("pk").first()


def example_places(town):
    """{placeholder: value} for the addresses of the screenshots and of the
    example town's buttons: town (its pk), person (number), business (id),
    district (the person's), organization (the watch)."""
    from world.models import Organization
    person, business = example_person(town), example_business(town)
    watch = Organization.objects.filter(settlement=town, kind="watch").order_by("number").first()
    return {"town": town.pk, "person": person.number if person else 1, "business": business.pk if business else 0,
            "district": person.district.number if person and person.district else 1,
            "organization": watch.number if watch else 1}


# Where the button "See it in the example town" of a chapter leads: {name:
# (URL name, the example_places it takes)}.
EXAMPLE_PAGES = {
    "settlement": ("world:settlement_detail", ["town"]),
    "people": ("world:person_list", ["town"]),
    "person": ("world:person_detail", ["town", "person"]),
    "businesses": ("world:business_list", ["town"]),
    "business": ("world:business_detail", ["town", "business"]),
    "districts": ("world:district_list", ["town"]),
    "map": ("world:town_map", ["town"]),
    "roles": ("world:role_list", ["town"]),
    "organizations": ("world:organization_list", ["town"]),
    "hooks": ("world:hook_list", ["town"]),
    "outbreaks": ("world:outbreak_list", ["town"]),
    "marks": ("world:mark_list", ["town"]),
}


def example_url(name, town):
    """The address of one of EXAMPLE_PAGES in this copy of the example town."""
    from django.urls import reverse
    url_name, keys = EXAMPLE_PAGES[name]
    places = example_places(town)
    return reverse(url_name, args=[places[key] for key in keys])

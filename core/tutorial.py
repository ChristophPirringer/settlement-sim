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
    ("settlement", _("Your settlement"), _("Getting started"),
     _("A town's own page: its leaders, resources, districts and people, and the way to everything else."), False),
    ("people", _("The people list"), _("The people"),
     _("Everyone who lives in a town, counted, filtered and sorted."), False),
    ("character", _("A character"), _("The people"),
     _("One inhabitant: the character sheet, family, a day in their life, their secrets, and how to change them."), False),
    ("businesses", _("Businesses"), _("The town"),
     _("Every shop, workshop, inn and temple, with its staff and what it sells."), False),
    ("districts", _("Districts"), _("The town"),
     _("The quarters of a town, their streets and who lives there."), False),
    ("map", _("The map"), _("The town"),
     _("The town drawn street by street, with its people at any hour of the day."), False),
    ("roles", _("Roles and organizations"), _("The town"),
     _("Who holds the offices, and the watch, guilds, gangs and companies."), False),
    ("hooks", _("Hooks and rumours"), _("Stories"),
     _("Adventures made from the people of a town, and the rumours the players hear."), False),
    ("outbreaks", _("Outbreaks and cults"), _("Stories"),
     _("Let a disease or a new faith loose and watch it spread."), False),
    ("bookmarks", _("Bookmarks and notes"), _("Your tools"),
     _("Keep track of the people and places you need, and write down what happened."), False),
    ("library", _("Saved people and businesses"), _("Your tools"),
     _("Keep a character or a business and take them to another town."), False),
    ("transfer", _("Import and export"), _("Your tools"),
     _("Files for your notes, your spreadsheet or another copy of the simulator."), False),
    ("reference", _("The rules reference"), _("The rules"),
     _("Races, classes, feats, items, deities and the rest of the rules, all linked."), False),
    ("spells", _("Spells"), _("The rules"),
     _("Finding a spell, and seeing it worked out for any caster level."), False),
    ("editor", _("The rules editor"), _("The rules"),
     _("Changing the rules data for everyone, and going back to the standard."), True),
)
GROUPS = (_("Getting started"), _("The people"), _("The town"), _("Stories"), _("Your tools"), _("The rules"))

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
    {"path": "/settlements/{town}/outbreaks/new-cult/",
     "run": "var form = document.querySelector('input[name=name]').form;"
            "form.querySelector('input[name=name]').value = 'The Lantern Bearers'; form.submit();"},
]

SHOTS = {
    # The real shots follow; the chapters show them in this order.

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

    # Your settlement
    "settlement-head": {
        "width": 1000,
        "path": "/settlements/{town}/",
        "clip": ["main .settlement-head", "main details.import-box"],
        "marks": [
            (1, "main .settlement-arms img", "", "before"),
            (2, "main .settlement-head-main .actions", "", "before"),
            (3, "main .settlement-head-facts dt", "", "before"),
            (4, "main details.import-box summary", "", "before"),
        ],
    },
    "settlement-leaders": {
        "path": "/settlements/{town}/",
        "clip": ["main section.overview-card"],
        "marks": [
            (1, "main table.leaders td a", "", "before"),
            (2, "main section.overview-card h3", "", "before"),
            (3, "main section.overview-card p a::text=All roles", "", "before"),
        ],
    },
    "settlement-figures": {
        "path": "/settlements/{town}/",
        "clip": ["main section.resources-panel", "main .generate-form"],
        "most": 1250,
        "marks": [
            (1, "main .resources-panel h2", "", "before"),
            (2, "main .resources-panel h2::text=Needs", "", "before"),
            (3, "main .districts-panel h2", "", "before"),
            (4, "main a.button::text=View people", "", "before"),
            (5, "main .generate-form button", "", "before"),
        ],
    },
    "settlement-overview": {
        "path": "/settlements/{town}/",
        "clip": ["main p.muted + .overview-grid"],
        "most": 820,
        "marks": [
            (1, "main p.muted + .overview-grid h2::text=Character", "", "before"),
            (2, "main p.muted + .overview-grid h2::text=Inhabitants by race", "", "before"),
            (3, "main p.muted + .overview-grid details.notes summary", "", "end"),
            (4, "main p.muted + .overview-grid h2::text=Inhabitants by class", "", "before"),
        ],
    },
    # The people list
    "people-summary": {
        "path": "/settlements/{town}/people/",
        "clip": ["main h1", "main .summary-grid"],
        "most": 640,
        "marks": [
            (1, "main details.import-box summary", "", "before"),
            (2, "main .summary-grid th::text=Class", "", "above"),
            (3, "main .summary-grid table:nth-child(2) tbody tr:nth-child(2) td.number a", "", "before"),
            (4, "main .summary-grid th::text=Level", "", "above"),
        ],
    },
    "people-list": {
        "path": "/settlements/{town}/people/?class=wizard",
        "clip": ["main #inhabitants", "main table.sortable tbody tr:nth-child(5)"],
        "marks": [
            (1, "main #inhabitants ~ .actions a", "", "before"),
            (2, "main .filter-note", "", "before"),
            (3, "main .filter-note a", "", "after"),
            (4, "main table.sortable thead th:nth-child(4) a", "", "above"),
            (5, "main table.sortable tbody tr:nth-child(1) td a", "", "before"),
            (6, "main table.sortable tbody tr:nth-child(2) td:last-child a", "", "after"),
        ],
    },
    # A character
    "character-head": {
        "path": "/settlements/{town}/people/{person}/",
        "clip": ["main h1", "main .sheet-header", "main .sheet-header + .actions"],
        "marks": [
            (1, "main .mark-line", "", "before"),
            (2, "main section.note", "", "before"),
            (3, "main .sheet-header dt::text=Lives in", "", "before"),
            (4, "main .sheet-header dt::text=Personality", "", "before"),
            (5, "main .sheet-header dt::text=Roles", "", "before"),
            (6, "main .sheet-header dt::text=Wealth", "", "before"),
            (7, "main .portrait img", "", "after"),
            (8, "main .sheet-header + .actions a", "", "before"),
        ],
    },
    "character-sheet": {
        "path": "/settlements/{town}/people/{person}/",
        "prepare": "document.querySelector('main #saves + table .d20-button').click();",
        "clip": ["main .sheet-grid", "main .attack-grid"],
        "marks": [
            (1, "main .sheet-grid h2::text=Abilities", "", "before"),
            (2, "main #saves", "", "before"),
            (3, "main #saves + table .d20-button", "", "above"),
            (4, "main #combat", "", "before"),
            (5, "main .attack-card", "", "before"),
        ],
    },
    "character-life": {
        "path": "/settlements/{town}/people/{person}/",
        "prepare": "document.querySelector('details.day-details').open = true;"
                   "document.querySelector('details.secrets').open = true;",
        "clip": ["main #day", "main details.secrets"],
        "most": 1500,
        "marks": [
            (1, "main details.day-details summary", "", "before"),
            (2, "main .day-plan tbody tr td:last-child a", "", "after"),
            (3, "main .day-buttons button", "", "before"),
            (4, "main .day-buttons a", "", "after"),
            (5, "main details.secrets summary", "", "before"),
            (6, "main .secret-severity", "", "before"),
            (7, "main .secret-actions a", "", "before"),
            (8, "main .secret-buttons button", "", "before"),
        ],
    },
    "character-edit": {
        "path": "/settlements/{town}/people/{person}/edit/",
        "clip": ["main h1", "main label::text=Level", "main [name=level]"],
        "marks": [
            (1, "main h1 + p", "", "before"),
            (2, "main label::text=Character class", "", "before"),
            (3, "main label::text=Level", "", "before"),
        ],
    },
    # Businesses
    "businesses-list": {
        "path": "/settlements/{town}/businesses/",
        "clip": ["main h1", "main table tbody tr:nth-child(3)"],
        "marks": [
            (1, "main details.import-box summary", "", "before"),
            (2, "main p.actions a", "", "before"),
            (3, "main table tbody tr:nth-child(1) td a", "", "before"),
            (4, "main table tbody tr:nth-child(1) td a::text=Edit", "", "before"),
            (5, "main table thead th:nth-child(4)", "", "above"),
            (6, "main table thead th:nth-child(7)", "", "above"),
        ],
    },
    "businesses-detail": {
        "path": "/settlements/{town}/businesses/{business}/",
        "clip": ["main h1", "main .table-scroll"],
        "marks": [
            (1, "main .mark-line", "", "before"),
            (2, "main section.note summary", "", "before"),
            (3, "main p a::text=Edit", "", "before"),
            (4, "main p.premises", "", "before"),
            (5, "main dl.facts dt::text=Fortune", "", "before"),
            (6, "main dl.facts dt::text=Guild", "", "before"),
            (7, "main .table-scroll th::text=Price", "", "above"),
            (8, "main .table-scroll .origin", "", "above"),
            (9, "main .table-scroll th::text=Skill", "", "above"),
        ],
    },
    # Districts
    "districts-list": {
        "path": "/settlements/{town}/districts/",
        "clip": ["main h1", "main table"],
        "marks": [
            (1, "main h1 + p", "", "before"),
            (2, "main table thead th:nth-child(2)", "", "above"),
            (3, "main table thead th:nth-child(5)", "", "above"),
            (4, "main table thead th:nth-child(8)", "", "above"),
        ],
    },
    "districts-detail": {
        "path": "/settlements/{town}/districts/{district}/",
        "clip": ["main h1", "main ul.deity-sites"],
        "most": 900,
        "marks": [
            (1, "main .mark-line", "", "before"),
            (2, "main p a::text=Rename", "", "before"),
            (3, "main dl.facts dt::text=Wealth", "", "before"),
            (4, "main h2::text=Streets", "", "before"),
            (5, "main ul.deity-sites li a", "", "after"),
        ],
    },
    # The map
    "map-day": {
        "path": "/settlements/{town}/map/",
        # Waits until the day is made and the people are on the map.
        "prepare": "new Promise(function (done) { var n = 0; var wait = setInterval(function () {"
                   " if (document.querySelector('.day-dial-kind').textContent.trim() || ++n > 450) {"
                   " clearInterval(wait); done(); } }, 200); })",
        "wait": 1500,
        "clip": ["main .map-head", "main .map-frame", "main .map-legend h2::text=Legend"],
        "marks": [
            (1, "main .map-downloads", "", "before"),
            (2, "main .day-dial", "", "before"),
            (3, "main .day-legend", "", "before"),
            (4, "main [data-day-people]", "", "before"),
            (5, "main [data-day-new]", "", "above"),
            (6, "main .map-layout .map-tools", "", "after"),
            (7, "main .map-banner", "", "before"),
            (8, "main #map-panel", "", "before"),
            (9, "main .map-seats h2", "", "before"),
            (10, "main .map-legend h2::text=Legend", "", "before"),
        ],
    },
    "map-lists": {
        "path": "/settlements/{town}/map/",
        # The legend beside the map would show at the picture's edge.
        "prepare": "document.querySelector('main .map-side').style.visibility = 'hidden';",
        "clip": ["main #map-symbol-list", "main #map-marker-list"],
        "marks": [
            (1, "main #map-symbol-list .map-list-tools", "", "before"),
            (2, "main .map-symbol-rows li input", "", "before"),
            (3, "main .map-symbol-rows li .map-only", "", "after"),
            (4, "main [data-marker-add]", "", "before"),
        ],
    },
    # Roles and organizations
    "roles-list": {
        "path": "/settlements/{town}/roles/",
        "clip": ["main h1", "main table tbody tr:nth-child(5)"],
        "marks": [
            (1, "main h2", "", "before"),
            (2, "main table tbody td a", "", "before"),
            (3, "main table tbody tr:nth-child(3) td:first-child .muted", "", "after"),
            (4, "main table thead th:nth-child(2)", "", "above"),
            (5, "main table tbody tr:nth-child(1) td:last-child a", "", "after"),
        ],
    },
    "roles-organizations": {
        "path": "/settlements/{town}/organizations/",
        "clip": ["main h1", "main table"],
        "marks": [
            (1, "main table tbody td a", "", "before"),
            (2, "main table thead th:nth-child(2)", "", "above"),
            (3, "main table thead th:nth-child(3)", "", "above"),
            (4, "main table thead th:nth-child(5)", "", "above"),
        ],
    },
    "roles-organization": {
        "path": "/settlements/{town}/organizations/{organization}/",
        "clip": ["main h1", "main dl.facts", "main .organization-sign", "main table tbody tr:nth-child(4)"],
        "marks": [
            (1, "main h1 + p a", "", "before"),
            (2, "main .organization-sign img", "", "before"),
            (3, "main table thead th", "", "above"),
        ],
    },
    # Hooks and rumours
    "hooks-list": {
        "path": "/settlements/{town}/hooks/",
        "clip": ["main h1", "main article.hook"],
        "marks": [
            (1, "main .actions a", "", "above"),
            (2, "main .actions button::text=Add another", "", "above"),
            (3, "main .actions button::text=Draw others", "", "above"),
            (4, "main article.hook h3 a", "", "before"),
            (5, "main article.hook details.hook-truth summary", "", "before"),
            (6, "main article.hook h4", "", "before"),
            (7, "main article.hook .verdict", "", "after"),
            (8, "main article.hook .hook-cast", "", "before"),
            (9, "main article.hook .mark-line", "", "before"),
        ],
    },
    "hooks-rumours": {
        "width": 1000,
        "path": "/settlements/{town}/hooks/rumours/",
        "clip": ["main h1", "main ul.rumour-sheet li:nth-child(6)"],
        "marks": [
            (1, "main button::text=Print", "", "before"),
            (2, "main ul.rumour-sheet li", "", "before"),
        ],
    },
    # Outbreaks and cults
    "outbreaks-list": {
        "width": 1000,
        "path": "/settlements/{town}/outbreaks/",
        "clip": ["main h1", "main table", "main table + p"],
        "marks": [
            (1, "main .actions a", "", "above"),
            (2, "main .actions a::text=New cult", "", "above"),
            (3, "main table tbody td a", "", "before"),
            (4, "main table + p a", "", "after"),
        ],
    },
    "outbreaks-form": {
        "width": 1000,
        "path": "/settlements/{town}/outbreaks/new/",
        "clip": ["main h1", "main form .actions"],
        "marks": [
            (1, "main label[for=o-name]", "", "before"),
            (2, "main label[for=o-disease]", "", "before"),
            (3, "main fieldset legend::text=Where it starts", "", "before"),
            (4, "main fieldset legend::text=How it spreads", "", "before"),
            (5, "main fieldset legend::text=What the town does", "", "before"),
            (6, "main form .actions button", "", "before"),
        ],
    },
    "outbreaks-detail": {
        "path": "/settlements/{town}/outbreaks/{outbreak}/",
        "clip": ["main h1", "main .outbreak-map"],
        "most": 900,
        "marks": [
            (1, "main h1 + p", "", "before"),
            (2, "main .day-control", "", "before"),
            (3, "main .day-control [data-play]", "", "above"),
            (4, "main .state-counts", "", "before"),
            (5, "main #o-curve", "", "before"),
            (6, "main .outbreak-map .map-tools", "", "after"),
        ],
    },
    "outbreaks-real": {
        "path": "/settlements/{town}/outbreaks/{outbreak}/",
        "clip": ["main .outbreak-real", "main form.actions", "main h2", "main table tbody tr:nth-child(4)"],
        "marks": [
            (1, "main .outbreak-real button", "", "before"),
            (2, "main form.actions a", "", "before"),
            (3, "main form.actions button::text=Roll again", "", "above"),
            (4, "main form.actions button::text=Work it out", "", "above"),
            (5, "main h2", "", "before"),
        ],
    },
    # Bookmarks and notes
    "bookmarks-list": {
        "width": 1000,
        "path": "/settlements/{town}/bookmarks/",
        "clip": ["main h1", "main article.note"],
        "marks": [
            (1, "main h2", "", "before"),
            (2, "main .mark-list li button", "", "after"),
            (3, "main h2::text=Notes", "", "before"),
            (4, "main article.note .entry-actions", "", "after"),
        ],
    },
    # Saved people and businesses
    "library-list": {
        "width": 1000,
        "path": "/settlements/library/",
        "clip": ["main h1", "main form"],
        "marks": [
            (1, "main table tbody input[type=checkbox]", "", "before"),
            (2, "main table tbody a::text=Export", "", "above"),
            (3, "main table tbody .entry-actions", "", "after"),
            (4, "main form label[for=library-settlement]", "", "before"),
        ],
    },
    # Import and export
    "transfer-import": {
        "width": 1000,
        "path": "/settlements/",
        "prepare": "document.querySelector('details.import-box').open = true;",
        "clip": ["main h1", "main table"],
        "marks": [
            (1, "main details.import-box summary", "", "before"),
            (2, "main details.import-box input[type=file]", "", "before"),
            (3, "main table .entry-actions", "", "after"),
        ],
    },
    # The rules reference
    "reference-class": {
        "path": "/rules/classes/wizard/",
        "clip": ["#side-nav", "main h1", "main table.class-table tbody tr:nth-child(5)"],
        "most": 900,
        "marks": [
            (1, "#side-nav a[href$='/rules/races/']", "", "end"),
            (2, "main dl.facts dt::text=Spellcasting", "", "before"),
            (3, "main dl.facts dd a::text=Spell list", "", "after"),
            (4, "main table.class-table th::text=Special", "", "above"),
            (5, "main table.class-table tbody td a", "", "after"),
        ],
    },
    # The rules editor
    "editor-index": {
        "as": "superadmin",
        "width": 1000,
        "path": "/rules/editor/",
        "clip": ["main h1", "main a::text=Reset all"],
        "marks": [
            (1, "main table tbody td a", "", "before"),
            (2, "main table tbody td a::text=Add", "", "after"),
            (3, "main h2", "", "before"),
            (4, "main a::text=Settings", "", "before"),
            (5, "main a::text=Reset all", "", "before"),
        ],
    },
    "editor-form": {
        "as": "superadmin",
        "width": 1000,
        "path": "/rules/editor/spells/1/",
        "clip": ["main p a::text=View page", "main h1", "main label::text=Is active"],
        "marks": [
            (1, "main p a::text=View page", "", "after"),
            (2, "main label::text=Slug", "", "before"),
            (3, "main details summary", "", "before"),
            (4, "main label::text=Is active", "", "before"),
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
    district (the person's), organization (the watch), outbreak (the first)."""
    from world.models import Organization
    person, business = example_person(town), example_business(town)
    watch = Organization.objects.filter(settlement=town, kind="watch").order_by("number").first()
    outbreak = town.outbreaks.order_by("number").first()
    return {"town": town.pk, "person": person.number if person else 1, "business": business.pk if business else 0,
            "district": person.district.number if person and person.district else 1,
            "organization": watch.number if watch else 1, "outbreak": outbreak.number if outbreak else 1}


# Where the button "See it in the example town" of a chapter leads: {name:
# (URL name, the example_places it takes)}.
EXAMPLE_PAGES = {
    "settlement": ("world:settlement_detail", ["town"]),
    "people": ("world:person_list", ["town"]),
    "person": ("world:person_detail", ["town", "person"]),
    "businesses": ("world:business_list", ["town"]),
    "business": ("world:business_detail", ["town", "business"]),
    "districts": ("world:district_list", ["town"]),
    "district": ("world:district_detail", ["town", "district"]),
    "organization": ("world:organization_detail", ["town", "organization"]),
    "rumours": ("world:rumour_list", ["town"]),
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

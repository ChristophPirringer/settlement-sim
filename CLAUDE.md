# Settlement Simulator: notes for Claude

A Django 5.2 web app that generates D&D 3.5 settlements from a seed: people
(race, class, level, abilities, skills, feats, spells, alignment, faith,
families, couples), businesses, professions, garrisons and holy sites.
Owners can hand-edit character sheets and businesses; the superadmin edits the
global rules data (and can reset it to the SRD).

## Layout
- `engine/`: pure Python rules and generation maths, no Django. Seeded
  randomness only (`make_rng`, `weighted_choice`); never the global `random`
  (nor numpy's). numpy and scipy only for the town map's geometry
  (`engine/townmap.py`).
- `rules/`: the rules data (models, `rules/data/srd/*.json`, `load_srd`),
  reference pages, the superadmin rules editor, the SRD reset.
- `world/`: Settlement, Person, Business; `generation.py` (people),
  `character_build.py` (feats, spells, features), `sheet*.py` (hand edits and
  the rules warnings on them), `previews.py` (class and level quotas).
- `desktop/`: the simulator as a program to double-click (`docs/desktop-app.md`):
  settings, start, window, updates, PyInstaller recipe. The normal setup never
  loads it. Nothing private may get into the program: see that file.
- `accounts/`, `core/` (home page, the tutorial: `core/tutorial.py` and
  `core/templates/core/tutorial/`), `config/` (settings), `templates/` (base),
  `static/`.
- `docs/generator-design.md`: how every part of generation works and why. Keep
  it up to date with each change to generation or rules data.

## Commands (Windows; Git Bash or PowerShell)
- Tests: `.venv/Scripts/python -m pytest -q -p no:cacheprovider` runs in
  parallel by default (`pytest.ini`: pytest-xdist, `-n 8 --dist loadfile`;
  about 2.5 minutes, one process would take far longer). `--dist loadfile` keeps a
  file's tests on one worker, so its shared towns are built once. A single
  file or test is the exception: add `-n 0`. Keep the run under 5 minutes.
- Server: `.venv/Scripts/python manage.py runserver`
- The app: `.venv/Scripts/python desktop/smoke.py` tries it from outside (half a
  minute); building it needs `requirements-desktop.txt`, then
  `.venv/Scripts/python -m PyInstaller desktop/app.spec --noconfirm` and the
  smoke test with the path of the built program. Run it after changing
  `config/`, `desktop/`, the packages or where data files lie.
- After changing `rules/data/srd/*.json`: `.venv/Scripts/python manage.py load_srd`
- Tutorial screenshots (`static/tutorial/`, needs Node 22+ and Chrome):
  `.venv/Scripts/python manage.py tutorial_shots` (`--only NAME` for some).
  Retake them after changing a page the tutorial shows; `tests/test_tutorial.py`
  fails when a shot in `core/tutorial.py` SHOTS was not taken.

## Conventions
- Anything that changes generated output raises `GENERATION_VERSION` in
  `world/generation.py` (settlements then show as outdated).
- Tests: the SRD is loaded once per session (`tests/conftest.py`); shared towns
  are built once per module with `make_town`; each test runs in a rolled-back
  transaction.
- Downloaded data (SRD sources) goes in its own new directory, and scripts
  that read it run with `python -I`. Conversion scripts stay out of the
  project; the JSON files they produce are what the project keeps.
- Rules numbers follow the 3.5 SRD/DMG; deviations are project decisions and
  are written down in `docs/generator-design.md`.
- `PATCHNOTES.md` (root) holds the patch notes and the project's version
  number. Every change a user would notice gets a line under "Unreleased" in
  the same piece of work, in plain words. When the user asks for a commit,
  "Unreleased" becomes a new version with the date (0.MINOR.PATCH: MINOR for
  features, PATCH for fixes and small improvements), naming the
  `GENERATION_VERSION` if it changed. Changes only to tests, docs or
  internals need no entry.
- User-facing text goes through Django's translation functions.
- Security: data only through the ORM; no `|safe`/`mark_safe` on user input;
  changes only by POST with `{% csrf_token %}`; lookups of user data include
  the owner (`get_object_or_404(Model, pk=pk, owner=request.user)`, strangers
  get a 404); forms list their fields (never `"__all__"`), the owner is set
  in code; the server validates everything; each such rule has a test that
  tries to break it.
- Commit and push only when the user asks. Commit messages end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

# Plan: a version that needs no technical knowledge

Status: discussed on 2026-12-18, **not started and not finally decided**. Today
someone has to install Python and Git, create a virtual environment and run
several commands (`README.md`, `setup-guide.html`).

## The three ways
1. **Host it once.** People only need a browser. Costs a server (about 5 to 20
   euros a month) and backups, and PostgreSQL instead of SQLite once several
   people generate large towns at the same time. Best if others are to use one
   shared copy.
2. **A downloadable app to double-click.** Python, Django and the libraries in
   one program per operating system (PyInstaller or Briefcase). It starts a
   small server on the user's own computer and opens the browser. About 150 to
   250 MB, mostly numpy and scipy. Best if everyone keeps their own towns,
   offline. This is the one we looked at more closely.
3. **A one-click start script** (`Start.bat`, `Start.command`, with `uv`
   fetching the right Python). The least work; the first start takes minutes
   and shows a terminal window. A possible first step towards 2.

## What option 2 needs
Rules, generation and pages stay as they are. The normal developer setup must
keep working as now.

- **Data folder:** the database moves from the program's folder to the user's
  own (such as `Documents/Settlement Simulator`).
- **Settings without `.env`:** the secret key is made on the first start and
  kept in that folder; `DEBUG` off, `ALLOWED_HOSTS` only this computer.
- **Desktop mode for accounts:** no email confirmation (today it is mandatory).
- **First-start page:** asks for the admin's name and password instead of
  `createsuperuser`.
- **Server and static files:** waitress and WhiteNoise, with `collectstatic`
  run when the app is built.
- **Start file** (new, about 50 lines): applies the migrations, loads the SRD
  on the first start, picks a free port, starts the server, opens the browser.
- **Building:** GitHub Actions for Windows, macOS and Linux with each release.
- **Later:** a note in the app when a newer version is out.

Already fine: the data files are found relative to the code, and large towns
are generated in threads, which works inside one program.

Rough size: about a day of a person's work for the settings, start file and
first-start page; the build for each operating system comes on top.

## Open questions
- Option 1 or 2 (or 3 first)?
- **The character sheet PDF** (`private/dnd35-character-sheet.pdf`) can
  probably not be given to others. The app must work without it: users add
  their own copy, or the app draws a sheet of its own.
- **Signing:** unsigned apps show a warning when first opened on Windows and
  macOS. Signing costs money (Apple about 99 dollars a year).
- Updating: a new version must migrate an existing database safely, so it
  should copy the old one first.

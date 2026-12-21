# The app: the simulator as a program to double-click

Built on 2026-12-21. For people who only want to use the Settlement Simulator:
they download one file, unpack it and start the program. No Python, no
terminal. How to install and use it is in `setup-guide.html`; this file is for
those who work on it.

The app is the normal site with a small server around it, on the user's own
computer. Everything of its own is in `desktop/`. The normal setup
(`manage.py`, `config/settings.py`) does not load any of it and works as before.

## What happens on a start
1. `launcher.py` makes the data folder and takes a lock (`app.lock`). If the
   app already runs, it only opens the browser at the running one.
2. `window.py` shows the small window with what is going on. Without a screen
   or tkinter, or with `--headless`, it goes on without one.
3. `prepare.py` makes the database ready: on the first start (about ten
   seconds) and on the first after an update.
4. waitress serves the site at `http://127.0.0.1:8765/` (another free port if
   that one is taken), for this computer only. WhiteNoise serves the static
   files from where they are.
5. The browser opens. While there is no superadmin, every page leads to
   `/desktop/start/`, which makes the first account. After that the page is closed.

Closing the window ends the program. If a large city is being generated, it asks first.

## Where the data is
| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\Settlement Simulator` |
| macOS | `~/Library/Application Support/Settlement Simulator` |
| Linux | `~/.local/share/settlement-simulator` |

Not in Documents, as first planned: that folder is often synchronized with a
cloud while in use, which can damage a database. The window's button *Data folder* opens it.

- `settlements.sqlite3`: everything (with `-wal` and `-shm` beside it while it runs)
- `backups/`: a copy made before each update, the last five
- `secret.key`: made on the first start
- `character-sheet.pdf`: put here by the user for the PDF export; not included
- `rules-loaded.json`: see "Updates"
- `log.txt`, `output.txt`: errors
- `app.lock`, `running.json`: which one runs, and where

The variable `SETTLEMENT_SIMULATOR_DATA` names another folder.

## What differs from the normal setup (`desktop/settings.py`)
- `DEBUG` off, only the names 127.0.0.1 and localhost, no `.env`.
- No emails: accounts need no address and no confirmation. A forgotten
  password is replaced in the window (*New password*); whoever sits at the
  computer owns the data anyway.
- Cookies have names of their own, so that a developer's server on the same
  computer does not log anyone out.
- Others who use the same computer can sign up with an invite code, as on the normal site.

## Updates
The user downloads the new version and replaces the program. The data stays
where it is. On the first start the database is copied, migrated and
`load_srd` is run.

`load_srd` writes over every standard entry of the rules. Entries that the
superadmin has changed are left alone: `rules-loaded.json` holds a fingerprint
of every entry as it was loaded (its fields, links and weight rules), and
whatever differs at the next update counts as changed. Such an entry gets
no news from later versions until the superadmin resets the rules data in the
rules editor. Standard entries that were deleted come back. A
database from the normal setup has no fingerprints, so nothing in it is
overwritten; only missing entries are added.

Data that was last opened by a newer version is not touched; the window says so.

## Building it
```
pip install -r requirements-desktop.txt
python -m desktop                                        # try it without building
python desktop/smoke.py                                  # the same, tried automatically
python -m PyInstaller desktop/app.spec --noconfirm       # dist/, two minutes
python desktop/smoke.py "dist/Settlement Simulator/Settlement Simulator.exe"
```
`python -m desktop` uses the real data folder; set `SETTLEMENT_SIMULATOR_DATA`
to keep apart from an installed app. `desktop/smoke.py` always uses a temporary one.

Each system can only build its own version. `.github/workflows/desktop.yml`
builds and tries all three on GitHub: by hand (tab *Actions*, once the file is
on the main branch), for pull requests that touch the app, and for version tags.

**A release:** give the version in `PATCHNOTES.md` a tag and push it:
```
git tag v0.26.0
git push origin v0.26.0
```
GitHub then builds the downloads and makes a draft release, which has to be
published by hand under *Releases*. The build fails if the tag is not the
version in the patch notes.

**Nothing private may get in.** PyInstaller adds a `db.sqlite3` it finds in the
project folder by itself. `private()` in `desktop/app.spec` keeps databases,
`.env`, keys and `private/` out, and `desktop/smoke.py` fails if one is inside.
Do not give away a program that was not checked with it.

A new package, app or data folder may have to be added to `desktop/app.spec`;
`desktop/smoke.py` finds most of what is missing.

## Known limits
- The program is not signed, so Windows and macOS warn when it is first
  opened. Signing costs money (Apple about 99 dollars a year).
- The macOS version is for Apple processors.
- The app does not look for newer versions itself.
- The official character sheet may not be given to others: users add their own
  copy, or do without the PDF export.

## Decided against, or later
- **Hosting one copy for everyone:** still possible, and independent of the
  app. It needs a server, PostgreSQL instead of SQLite once several people
  generate large towns at the same time, HTTPS and a mail service.
- **A start script** instead of a program: shows a terminal and takes minutes the first time.
- **A single file** instead of a folder: it would unpack 200 MB at each start.

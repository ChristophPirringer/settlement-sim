# Setup and Startup Guide

For working on the project. To only use it, there is a program to double-click:
`setup-guide.html`, and `docs/desktop-app.md` for how it is made.

This guide covers installing the project on Windows, starting it for daily
work, and fixing common problems. All commands are for **PowerShell**
(the default terminal in VS Code).

## 1. Requirements

- Python 3.13 (check with `py --version`)
- Git (check with `git --version`)
- VS Code with the Microsoft Python extension

## 2. First-time setup

Run these once, from the project folder (the one containing `manage.py`).

1. **Create the virtual environment:**
   ```powershell
   py -3.13 -m venv .venv
   ```
2. **Activate it:**
   ```powershell
   .venv\Scripts\Activate.ps1
   ```
   The prompt should now start with `(.venv)`.
   If PowerShell reports an execution policy error, run this once and retry:
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```
3. **Install the dependencies:**
   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
4. **Settings:** copy `.env.example` to `.env` and give it a fresh secret key:
   ```powershell
   Copy-Item .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```
   Put the printed key after `SECRET_KEY=` in `.env`.
5. **Create the database, load the rules and make your admin account:**
   ```powershell
   python manage.py migrate
   python manage.py load_srd
   python manage.py createsuperuser
   ```
6. **Start the server** (see section 3) and open http://127.0.0.1:8000.
   The Settlement Simulator's home page means the setup worked.

In VS Code, select the project's interpreter once: press `Ctrl+Shift+P`,
choose **Python: Select Interpreter**, and pick the one inside `.venv`.

## 3. Daily startup

1. Open the project folder in VS Code.
2. Open a PowerShell terminal (`` Ctrl+` ``).
3. If the prompt does not start with `(.venv)`, activate the environment:
   ```powershell
   .venv\Scripts\Activate.ps1
   ```
4. Start the development server:
   ```powershell
   python manage.py runserver
   ```
5. Open http://127.0.0.1:8000 in a browser.

6. To carry on with Claude Code where you left off: `claude --continue`.

**Stopping the server:** press `Ctrl+C` in its terminal.

**Working while the server runs:** the server occupies its terminal. Open a
second terminal (the **+** button) for Git and other commands, and activate
the virtual environment there too.

The server reloads automatically when you save code changes. Restart it
manually only if it crashed, if you installed a new package, or if you
changed something outside the code.

## 4. Changing dependencies

After installing a new package with `pip install ...`, update the list:

```powershell
pip freeze | Out-File -Encoding utf8 requirements.txt
```

Commit `requirements.txt` so others (and future you) can recreate the
environment.

## 5. Key concepts

**Virtual environment (`.venv`):** a private copy of Python with its own
installed packages, so this project's versions never clash with other
projects or the system. It is active when `(.venv)` appears at the start of
the prompt. It is independent of the server: the venv decides which Python
your terminal uses, while the server is a running program.

**`python manage.py migrate`:** creates and updates the database tables to
match Django's built-in models and the project's own. Migrations are
version control for the database structure. Run it after pulling new code
and whenever models change.

**`python manage.py runserver`:** starts a local development server for
viewing the site in the browser. It is for development only; production
uses a different server.

## 6. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `django-admin` or other command "not found" | Package installed outside the virtual environment | Activate the venv (check for `(.venv)`), then install again |
| `git` not recognized in the VS Code terminal | VS Code started before Git was installed, so its PATH is outdated | Fully close and reopen VS Code |
| `source` not recognized | `source` is a bash command, not PowerShell | Use `.venv\Scripts\Activate.ps1` |
| Activation script blocked by execution policy | PowerShell restricts scripts by default | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Terminal shows `UCRT64` or `bash` in the prompt | Wrong shell (MSYS2/Git Bash) | Switch the terminal profile to PowerShell |
| Project moved to another folder and the venv fails | A venv stores absolute paths | Delete `.venv` and repeat steps 1 to 3 of the first-time setup |
| `pytest: error: unrecognized arguments: -n 8 --dist loadfile` | pytest-xdist (parallel tests) is not installed yet | `pip install -r requirements.txt` |

## 7. Running the tests

With the virtual environment active, from the project folder:

```powershell
python -m pytest
```

The tests run in 8 parallel workers (pytest-xdist, set in `pytest.ini` as
`-n 8 --dist loadfile`); the full suite takes about two and a half minutes,
far less than in one process. `--dist loadfile` keeps each test file on one
worker, so the sample towns a file shares are built only once.

Running a single file or test is the exception; run it in one process,
which starts faster:

```powershell
python -m pytest -n 0 tests/test_roles.py
```

## 8. Roles

A user is a normal account. A moderator is an account with Staff status
ticked and the Moderator group. A superadmin is an account with Superuser
status. Roles are defined in `accounts/roles.py`. To make a moderator, open
/admin/, go to Users, tick Staff status and add the Moderator group.

## 9. After changing the rules data or a page

- After editing `rules/data/srd/*.json`: `python manage.py load_srd`.
- After changing a page the tutorial shows, take its pictures again
  (needs Node.js 22 or later and Chrome):
  ```powershell
  python manage.py tutorial_shots
  ```
  `--only NAME` retakes only some of them (the names are in
  `core/tutorial.py`, SHOTS).

## 10. The app

`python -m desktop` starts the simulator as the packaged program does, with
its own data folder; `python desktop/smoke.py` tries it automatically. Building
and releasing it is described in `docs/desktop-app.md`. For building, install
`requirements-desktop.txt`. After `pip freeze` (section 4), take PyInstaller and
the packages it brought (altgraph, pefile, pywin32-ctypes, setuptools) out of
`requirements.txt` again: the site does not need them.

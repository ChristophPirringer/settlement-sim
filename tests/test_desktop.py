"""The app to double-click (desktop/). desktop/smoke.py tries it as a whole."""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import urllib.request

import pytest
from django.contrib.auth import get_user_model
from django.db import connection

from desktop import accounts, launcher, paths, prepare
from rules.models import BusinessType, Disease, Race, RacialTrait
from rules.reset import reset_to_standard

ROOT = paths.ROOT
PASSWORD = "a-long-test-password-1"


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    """The app's data never goes to the real folder of whoever runs the tests."""
    monkeypatch.setenv(paths.VARIABLE, str(tmp_path))
    return tmp_path


@pytest.fixture
def app_client(db, settings, client):
    """The app's own pages, without its database and folders."""
    settings.INSTALLED_APPS = ["desktop", *settings.INSTALLED_APPS]
    settings.ROOT_URLCONF = "desktop.urls"
    settings.MIDDLEWARE = [*settings.MIDDLEWARE, "desktop.middleware.FirstStart"]
    settings.ACCOUNT_EMAIL_VERIFICATION = "none"
    return client


# --- The pages ----------------------------------------------------------------------------

def make_account(client, **changes):
    return client.post("/desktop/start/", {
        "username": "keeper", "password1": PASSWORD, "password2": PASSWORD, **changes})


def test_the_first_visit_makes_the_superadmin(app_client):
    for page in ("/", "/settlements/", "/accounts/login/", "/admin/"):
        assert app_client.get(page).headers["Location"] == "/desktop/start/", page
    assert app_client.get("/desktop/start/").status_code == 200
    assert make_account(app_client).headers["Location"] == "/"
    user = get_user_model().objects.get()
    assert user.is_superuser and user.is_staff and user.check_password(PASSWORD)
    assert app_client.get("/settlements/").status_code == 200  # logged in


def test_there_is_only_one_first_account(app_client):
    make_account(app_client)
    app_client.logout()
    assert make_account(app_client, username="intruder").headers["Location"] == "/"
    assert app_client.get("/desktop/start/").headers["Location"] == "/"
    assert [user.username for user in get_user_model().objects.all()] == ["keeper"]


def test_the_first_account_is_checked(app_client):
    for wrong in ({"password2": "other"}, {"password1": "123", "password2": "123"}, {"username": ""}):
        assert make_account(app_client, **wrong).status_code == 200
    assert not get_user_model().objects.exists()
    # Nothing but the name and the password is taken from the form.
    make_account(app_client, email="x@example.com", first_name="X")
    user = get_user_model().objects.get()
    assert (user.email, user.first_name) == ("", "")


def test_the_first_account_needs_the_page_itself(app_client):
    """Another website cannot make the account in someone's name."""
    from django.test import Client
    assert make_account(Client(enforce_csrf_checks=True)).status_code == 403
    assert not get_user_model().objects.exists()


def test_a_forgotten_password_is_set_in_the_window(app_client):
    make_account(app_client)
    app_client.logout()
    page = app_client.get("/accounts/password/reset/")
    assert page.status_code == 200 and b"New password" in page.content
    assert app_client.get("/desktop/alive/").json() == {"app": launcher.SIGN, "version": paths.app_version()}

    get_user_model().objects.create_user(username="anna", password=PASSWORD)
    assert accounts.usernames() == ["keeper", "anna"]
    assert accounts.set_password("anna", "one-new-password", "another-one") and accounts.set_password("anna", "123", "123")
    assert get_user_model().objects.get(username="anna").check_password(PASSWORD)
    assert accounts.set_password("anna", "one-new-password", "one-new-password") == ""
    assert get_user_model().objects.get(username="anna").check_password("one-new-password")


def test_the_normal_site_has_none_of_it(client, db):
    assert client.get("/desktop/start/").status_code == 404
    assert client.get("/").status_code == 200


# --- The settings and the start -------------------------------------------------------------

def test_the_settings_are_safe(folder):
    code = ("import json; from desktop import settings as s; print(json.dumps([s.SECRET_KEY, s.DEBUG, s.ALLOWED_HOSTS,"
            " str(s.DATABASES['default']['NAME']), str(s.CHARACTER_SHEET_PDF), s.EMAIL_BACKEND]))")
    environment = {**os.environ, "SECRET_KEY": "from-outside", "DEBUG": "True", "ALLOWED_HOSTS": "*"}

    def read():
        return json.loads(subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=environment, check=True,
                                         capture_output=True, text=True).stdout)
    key, debug, hosts, database, sheet, mail = read()
    assert len(key) >= 50 and not debug and hosts == ["127.0.0.1", "localhost"]
    assert database == str(folder / "settlements.sqlite3") and sheet == str(folder / "character-sheet.pdf")
    assert mail.endswith("dummy.EmailBackend")
    assert read()[0] == key == (folder / "secret.key").read_text()  # kept: everyone stays logged in


def test_the_server_listens_to_this_computer_only():
    first = launcher.listen(0)
    address, port = first.getsockname()
    assert address == "127.0.0.1"
    first.listen()
    second = launcher.listen(port)  # taken: another one
    assert second.getsockname()[0] == "127.0.0.1" and second.getsockname()[1] != port
    first.close()
    second.close()


def test_only_one_runs_at_a_time(folder, capsys, monkeypatch):
    lock = launcher.Lock()
    assert lock.take() and not launcher.Lock().take()
    monkeypatch.setattr(launcher, "WAIT", 0.1)
    assert launcher.main(["--headless", "--no-browser"]) == 1  # it does not answer
    opened = []
    monkeypatch.setattr(launcher, "running_url", lambda: "http://127.0.0.1:1/")
    monkeypatch.setattr(launcher.webbrowser, "open", opened.append)
    assert launcher.main(["--headless"]) == 0 and opened == ["http://127.0.0.1:1/"]
    lock.file.close()


def test_another_program_at_the_port_is_not_taken_for_the_app(folder, monkeypatch):
    assert launcher.running_url() is None
    for text in ("", "[]", '{"port": "x"}'):
        (folder / "running.json").write_text(text)
        assert launcher.running_url() is None, text
    with socket.socket() as free:  # nobody answers there
        free.bind(("127.0.0.1", 0))
        (folder / "running.json").write_text(json.dumps({"port": free.getsockname()[1]}))
        assert launcher.running_url() is None

    class Answer:
        def __init__(self, text):
            self.text = text

        def read(self):
            return self.text

        def __enter__(self):
            return self

        def __exit__(self, *error):
            pass
    (folder / "running.json").write_text('{"port": 5}')
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout: Answer('{"app": "other"}'))
    assert launcher.running_url() is None
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout: Answer(json.dumps({"app": launcher.SIGN})))
    assert launcher.running_url() == "http://127.0.0.1:5/"


def test_the_version_is_the_one_in_the_patch_notes():
    assert f"\n## {paths.app_version()} (" in (ROOT / "PATCHNOTES.md").read_text(encoding="utf-8")


# --- Updates -------------------------------------------------------------------------------------

def test_copies_are_made_and_only_the_last_ones_kept(folder):
    with sqlite3.connect(paths.database()) as database:
        database.execute("CREATE TABLE towns (name)")
        database.execute("INSERT INTO towns VALUES ('Millbrook')")
    database.close()
    (folder / "backups").mkdir()
    for year in range(2001, 2010):
        (folder / "backups" / f"settlements-{year}-01-01-000000.sqlite3").write_text("old")
    copy = prepare.back_up()
    copied = sqlite3.connect(copy)
    assert copied.execute("SELECT name FROM towns").fetchall() == [("Millbrook",)]
    copied.close()
    names = sorted(path.name[12:16] for path in (folder / "backups").iterdir())
    assert len(names) == prepare.BACKUPS_KEPT and names[:4] == ["2006", "2007", "2008", "2009"]


@pytest.fixture
def no_copies(monkeypatch):
    """The copy is of the app's database, which the tests do not have."""
    made = []
    monkeypatch.setattr(prepare, "back_up", lambda: made.append(1))
    return made


def test_an_update_keeps_the_rules_changed_by_hand(srd_loaded, folder, no_copies, monkeypatch):
    prepare._write_state({"files": "of the old version", "entries": prepare.fingerprints()})
    elf, dwarf, trade = Race.objects.get(slug="elf"), Race.objects.get(slug="dwarf"), BusinessType.objects.get(slug="bakers")
    trait = dwarf.traits.order_by("pk").first()
    names = {"dwarf": dwarf.name, "description": trait.description}
    Race.objects.filter(pk=elf.pk).update(name="Moon elf")            # by the superadmin
    trade.professions.clear()                                          # only a link
    own = Race.objects.create(slug="fishfolk", name="Fishfolk", source=elf.source)

    prepare.prepare()

    assert no_copies
    assert Race.objects.get(slug="elf").name == "Moon elf"
    assert not BusinessType.objects.get(slug="bakers").professions.exists()
    assert Race.objects.filter(pk=own.pk).exists()
    # An entry nobody changed gets the new version's values.
    old = prepare._read_state()
    entries = prepare.fingerprints()
    Race.objects.filter(pk=dwarf.pk).update(name="An older name")
    RacialTrait.objects.filter(pk=trait.pk).update(description="An older text")
    now = prepare.fingerprints()
    for table, slug in ((Race._meta.db_table, "dwarf"), (RacialTrait._meta.db_table, trait.slug)):
        assert now[table][slug] != entries[table][slug]
        old["entries"][table][slug] = now[table][slug]  # as if loaded like this
    prepare._write_state({**old, "files": "again an older version"})
    prepare.prepare()
    assert Race.objects.get(slug="dwarf").name == names["dwarf"]
    assert RacialTrait.objects.get(pk=trait.pk).description == names["description"]
    assert Race.objects.get(slug="elf").name == "Moon elf"  # still kept, two updates later
    # Nothing to do: nothing is copied or loaded.
    no_copies.clear()
    monkeypatch.setattr(prepare, "call_command", lambda *args, **kwargs: pytest.fail("loaded again"))
    prepare.prepare()
    assert not no_copies


def test_after_a_reset_updates_reach_everything(srd_loaded, folder, no_copies, settings,
                                               django_capture_on_commit_callbacks):
    Race.objects.filter(slug="elf").update(name="Moon elf")
    prepare.prepare()  # nothing is known yet, so everything counts as changed
    assert prepare.edited_entries(prepare._read_state()["entries"])
    settings.INSTALLED_APPS = ["desktop", *settings.INSTALLED_APPS]
    with django_capture_on_commit_callbacks(execute=True):
        reset_to_standard()
    assert Race.objects.get(slug="elf").name != "Moon elf"
    assert not prepare.edited_entries(prepare._read_state()["entries"])


def test_without_a_state_nothing_is_overwritten(srd_loaded, folder, no_copies):
    """A database brought along from the normal setup."""
    Race.objects.filter(slug="elf").update(name="Moon elf")
    Disease.objects.filter(slug="shakes").delete()
    prepare.prepare()
    assert Race.objects.get(slug="elf").name == "Moon elf"
    assert Disease.objects.filter(slug="shakes").exists()  # what is missing comes


def test_data_of_a_newer_version_is_left_alone(srd_loaded, folder, no_copies):
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO django_migrations (app, name, applied) VALUES ('world', '9999_future', '2030-01-01')")
    with pytest.raises(prepare.NewerData) as error:
        prepare.prepare()
    assert "newer version" in launcher.explain(error.value) and not no_copies


# --- The program --------------------------------------------------------------------------------

def test_nothing_private_goes_into_the_program():
    """PyInstaller packs a db.sqlite3 it finds beside the code."""
    text = (ROOT / "desktop" / "app.spec").read_text(encoding="utf-8")
    code = text[text.index("def private("):text.index("analysis.datas = ")]
    space = {"Path": __import__("pathlib").Path}
    exec(code, space)
    for name in ("db.sqlite3", "db.sqlite3-wal", ".env", "private/dnd35-character-sheet.pdf", "a\\private\\b", "secret.key"):
        assert space["private"](name), name
    for name in ("static/css/site.css", "sqlite3.dll", "_sqlite3.pyd", "django/db/backends/sqlite3/base.py", "rules/data/srd/ogl.md"):
        assert not space["private"](name), name
    assert "analysis.datas if not private(" in text and "analysis.binaries if not private(" in text
    for wanted in ("private/", ".env\n", "db.sqlite3"):
        assert wanted in (ROOT / ".gitignore").read_text(encoding="utf-8")

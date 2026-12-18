"""Take the tutorial's screenshots: python manage.py tutorial_shots

Starts the site on a spare port, logs in two temporary accounts (an
ordinary member and a superadmin, removed again at the end, with the
member's copy of the example town), runs SETUP in that town (a portrait,
bookmarks, a note, an outbreak: what a user would do there) and lets
tutorial_shots.mjs (Node 22 or later) take each shot of core/tutorial.py
SHOTS in headless Chrome. The pictures and their marks' positions go to
static/tutorial/. Take them again after a change to a page the tutorial
shows; --only takes some of them.
"""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY, get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.core.management.base import BaseCommand, CommandError

from core.tutorial import SETUP, SHOT_DIR, SHOTS, example_places, example_town

CHROME = ("C:/Program Files/Google/Chrome/Application/chrome.exe",
          "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser")
SCRIPT = Path(__file__).with_name("tutorial_shots.mjs")


def spare_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Command(BaseCommand):
    help = "Take the tutorial's screenshots (static/tutorial/)."

    def add_arguments(self, parser):
        parser.add_argument("--only", nargs="+", metavar="NAME", help="Only these shots.")
        parser.add_argument("--chrome", help="Path to Chrome or Chromium.")

    def handle(self, *args, only=None, chrome=None, **options):
        chrome = chrome or next((path for path in CHROME if Path(path).exists()), None)
        if not chrome:
            raise CommandError("Chrome not found: give its path with --chrome.")
        if not shutil.which("node"):
            raise CommandError("Node.js (22 or later) is needed to take the shots.")
        unknown = set(only or ()) - set(SHOTS)
        if unknown:
            raise CommandError(f"No such shot: {', '.join(sorted(unknown))}")
        shots = {name: SHOTS[name] for name in (only or SHOTS)}
        SHOT_DIR.mkdir(parents=True, exist_ok=True)

        users, sessions, server = [], [], None
        try:
            cookies = {}
            for role, superuser in (("member", False), ("superadmin", True)):
                user = get_user_model().objects.create(
                    username=f"tutorial-camera-{role}", is_superuser=superuser, is_staff=superuser)
                user.set_unusable_password()
                user.save()
                users.append(user)
                session = SessionStore()
                session[SESSION_KEY] = str(user.pk)
                session[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
                session[HASH_SESSION_KEY] = user.get_session_auth_hash()
                session.create()
                sessions.append(session)
                cookies[role] = session.session_key

            # The example town, as every user gets it, for the member.
            self.stdout.write("Making the example town ...")
            places = example_places(example_town(users[0]))

            port = spare_port()
            base = f"http://127.0.0.1:{port}"
            server = subprocess.Popen(
                [sys.executable, str(Path(settings.BASE_DIR) / "manage.py"), "runserver", "--noreload", "--insecure",
                 f"127.0.0.1:{port}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _attempt in range(120):
                try:
                    urllib.request.urlopen(base + "/", timeout=2)
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                raise CommandError("The site did not start.")

            with tempfile.TemporaryDirectory() as folder:
                job = Path(folder) / "job.json"
                job.write_text(json.dumps({
                    "chrome": chrome, "base": base, "port": spare_port(), "cookies": cookies,
                    "cookie_name": settings.SESSION_COOKIE_NAME, "out": str(SHOT_DIR), "shots": shots,
                    "places": places, "setup": SETUP,
                }), encoding="utf-8")
                done = subprocess.run(["node", str(SCRIPT), str(job)])
            if done.returncode:
                raise CommandError("Some shots could not be taken (see above).")
            # Shots no longer in SHOTS go, with their images.
            index = SHOT_DIR / "shots.json"
            kept = {name: shot for name, shot in json.loads(index.read_text(encoding="utf-8")).items()
                    if name in SHOTS}
            index.write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
            for image in SHOT_DIR.glob("*.webp"):
                if image.stem not in SHOTS:
                    image.unlink()
            self.stdout.write(self.style.SUCCESS(f"{len(shots)} shots in {SHOT_DIR}"))
        finally:
            if server:
                server.terminate()
                server.wait(timeout=20)
            for session in sessions:
                session.delete()
            for user in users:
                user.delete()

"""Tries the app from outside, as someone who uses it would, with data of its own:

    python desktop/smoke.py                          the app as it is here
    python desktop/smoke.py "dist/.../the program"   the packaged program

Starts it, makes the first account, generates the tutorial's example town,
opens its map and people, starts the app a second time and again after it was
ended. Only the standard library. Exits with 1 if anything is wrong."""
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

START = 180  # seconds a start may take


class App:
    def __init__(self, command, folder):
        self.command, self.folder = command, Path(folder)
        self.browser = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def launch(self):
        environment = {**os.environ, "SETTLEMENT_SIMULATOR_DATA": str(self.folder)}
        environment.pop("DJANGO_SETTINGS_MODULE", None)
        return subprocess.Popen([*self.command, "--headless", "--no-browser", "--port", "0"], env=environment,
                                stdout=subprocess.DEVNULL)

    def start(self):
        (self.folder / "running.json").unlink(missing_ok=True)
        self.process, begun = self.launch(), time.monotonic()
        while time.monotonic() - begun < START:
            if self.process.poll() is not None:
                break
            try:
                port = json.loads((self.folder / "running.json").read_text())["port"]
                self.url = f"http://127.0.0.1:{port}"
                self.get("/desktop/alive/")
                print(f"started in {time.monotonic() - begun:.0f} s at {self.url}", flush=True)
                return
            except (OSError, ValueError):
                time.sleep(0.3)
        raise SystemExit(f"It did not start.\n{self.log()}")

    def end(self):
        self.process.kill()
        self.process.wait()

    def log(self):
        return "\n".join(path.read_text(encoding="utf-8", errors="replace")[-4000:]
                         for path in (self.folder / "log.txt", self.folder / "output.txt") if path.exists())

    def get(self, path, data=None, headers=None):
        """(address after redirects, status, body)."""
        body = urllib.parse.urlencode(data).encode() if data is not None else None
        request = urllib.request.Request(self.url + path, body, {"Referer": self.url + path, **(headers or {})})
        try:
            with self.browser.open(request, timeout=300) as answer:
                return answer.url.removeprefix(self.url), answer.status, answer.read()
        except urllib.error.HTTPError as error:
            return path, error.code, error.read()

    def send(self, page, data, to=None):
        """Fill in a page's form, with its csrf token."""
        _url, _status, html = self.get(page)
        token = re.search(rb'name="csrfmiddlewaretoken" value="(\w+)"', html)[1].decode()
        return self.get(to or page, {"csrfmiddlewaretoken": token, **data})


def check(what, right):
    print("ok   " if right else "WRONG", what, flush=True)
    if not right:
        raise AssertionError(what)


def check_contents(program):
    """Nothing private of whoever built it is inside."""
    top = program.parent.parent if program.parent.name == "MacOS" else program.parent
    found = [path for path in top.rglob("*") if ".sqlite3" in path.name or path.name.startswith(".env")
             or path.name in ("secret.key", "private", "dnd35-character-sheet.pdf")]
    check(f"no private files inside {found or ''}", not found)


def run(command, folder):
    app = App(command, folder)
    app.start()
    try:
        url, status, html = app.get("/")
        check("the first page asks for an account", url == "/desktop/start/" and b"password1" in html)
        style = re.search(rb'href="(/static/css/site\.css[^"]*)"', html)[1].decode()
        check("styles are served", app.get(style)[1] == 200)
        check("other host names are refused", app.get("/", headers={"Host": "example.com"})[1] == 400)
        password = "a-long-test-password-1"
        url, status, html = app.send("/desktop/start/", {
            "username": "keeper", "password1": password, "password2": password})
        check("the account is made and logged in", url == "/" and b"keeper" in html)
        check("no second first account", app.get("/desktop/start/")[0] == "/")
        begun = time.monotonic()
        url, status, html = app.send("/tutorial/", {"to": "map"}, to="/tutorial/example/")
        check(f"the example town is generated ({time.monotonic() - begun:.0f} s)",
              status == 200 and url.endswith("/map/") and b"<svg" in html)
        town = url.removesuffix("map/")
        for page in ("", "people/", "people/1/", "businesses/", "outbreaks/"):
            check(f"page {page or 'settlement'}", app.get(town + page)[1] == 200)
        app.send(town + "people/1/", {}, to=town + "people/1/portrait/")
        check("a portrait is drawn", b"<svg" in app.get(town + "people/1/portrait.svg")[2])
        check("the account pages", app.get("/accounts/logout/")[1] == app.get("/accounts/password/change/")[1] == 200)
        check("the rules editor", app.get("/rules/editor/")[1] == 200)
        check("the licence of the rules", app.get("/rules/license/")[1] == 200)
        check("a second start finds the first", app.launch().wait(60) == 0)
        app.end()
        app.start()
        check("the town and the login are still there", app.get(town)[0] == town)
        check("nothing went wrong meanwhile", " ERROR " not in re.sub(r".*DisallowedHost.*", "", app.log()))
    except BaseException:
        print(app.log())
        raise
    finally:
        app.end()


if __name__ == "__main__":
    here = Path(__file__).resolve().parent.parent
    os.chdir(here)
    program = [str(Path(sys.argv[1]).resolve())] if len(sys.argv) > 1 else [sys.executable, "-m", "desktop"]
    if len(sys.argv) > 1:
        check_contents(Path(program[0]))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        run(program, data)
    print("All well.")

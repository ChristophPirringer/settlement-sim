"""Starts the app: one server for this computer only, a small window that says
how far it is, and the browser. See docs/desktop-app.md."""
import argparse
import json
import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

from . import paths

PORT = 8765           # the usual one, so bookmarks in the browser keep working
SIGN = "settlement-simulator"
THREADS = 8
WAIT = 120            # seconds a second start waits for the first to be ready
log = logging.getLogger("desktop")


# --- Only one at a time -----------------------------------------------------------------------

class Lock:
    """Held as long as the app runs; the system releases it if the app dies."""

    def __init__(self):
        self.file = open(paths.data_dir() / "app.lock", "a+")

    def take(self):
        try:
            if sys.platform == "win32":
                import msvcrt
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


def _running_file():
    return paths.data_dir() / "running.json"


def running_url():
    """The address of the app that already runs, None if it does not answer."""
    try:
        port = int(json.loads(_running_file().read_text(encoding="utf-8"))["port"])
        url = f"http://127.0.0.1:{port}/"
        with urllib.request.urlopen(url + "desktop/alive/", timeout=3) as answer:
            return url if json.load(answer).get("app") == SIGN else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# --- The server -------------------------------------------------------------------------------

def listen(port=PORT):
    """A socket on this computer only: at the usual port, or at any free one."""
    for wanted in (port, 0):
        found = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform == "win32":  # Windows would otherwise share a port that is in use
            found.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            found.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            found.bind(("127.0.0.1", wanted))
            return found
        except OSError:
            found.close()
    raise OSError("No free port")


class App:
    """The server and what it needs."""

    def __init__(self, port=PORT):
        self.port, self.server, self.url = port, None, None

    def start(self, report=lambda text: None):
        """Returns once the pages can be opened."""
        os.environ["DJANGO_SETTINGS_MODULE"] = "desktop.settings"
        import django
        django.setup()
        from .prepare import prepare
        prepare(report)

        from django.core.wsgi import get_wsgi_application
        from django.db import connection
        from waitress import create_server
        connection.close()  # each thread has its own
        report("Opening ...")
        place = listen(self.port)
        self.server = create_server(get_wsgi_application(), sockets=[place], threads=THREADS, ident=None)
        self.port = place.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        threading.Thread(target=self.server.run, daemon=True, name="server").start()
        _running_file().write_text(json.dumps({"port": self.port}), encoding="utf-8")
        log.info("Version %s runs at %s", paths.app_version(), self.url)

    def busy(self):
        """Whether a large city is being generated in the background."""
        from world.jobs import running
        return running()

    def stop(self):
        _running_file().unlink(missing_ok=True)
        if self.server:
            self.server.close()


def explain(error):
    """What to tell the user about a failed start."""
    if type(error).__name__ == "NewerData":
        return ("Your settlements were last opened with a newer version of the Settlement Simulator. "
                "Please download the newest version. Nothing was changed.")
    return (f"The Settlement Simulator could not start: {error}\n\nYour settlements are still there. "
            f"Details are in {paths.data_dir() / 'log.txt'}.")


# --- Starting it ---------------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(prog=paths.NAME)
    parser.add_argument("--headless", action="store_true", help="no window: runs until Ctrl+C")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--port", type=int, default=PORT)
    folder = paths.data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:  # a program without a console
        sys.stdout = sys.stderr = open(folder / "output.txt", "w", encoding="utf-8", buffering=1)
    options = parser.parse_args(argv)

    lock = Lock()
    if not lock.take():
        return _already_running(options)
    app = App(options.port)
    if not options.headless:
        try:
            from .window import Window
            window = Window(app, browser=not options.no_browser)
        except Exception as error:  # no tkinter or no screen
            print(f"No window: {error}", file=sys.stderr)
        else:
            window.run()
            _end(0)
    try:
        app.start(lambda text: print(text, flush=True))
    except Exception as error:
        log.exception("Start failed")
        print(explain(error), file=sys.stderr)
        return 1
    print(f"Open {app.url} in your browser. Ctrl+C ends the program.", flush=True)
    if not options.no_browser:
        webbrowser.open(app.url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        app.stop()
    _end(0)


def _already_running(options):
    """Started a second time: show the one that runs."""
    until = time.monotonic() + WAIT
    while time.monotonic() < until:
        url = running_url()
        if url:
            print(f"Already running at {url}")
            if not options.no_browser:
                webbrowser.open(url)
            return 0
        time.sleep(0.5)
    print("The Settlement Simulator already runs but does not answer.", file=sys.stderr)
    return 1


def _end(code):
    """Leave at once, also with a thread still at work: the database undoes
    what it had not finished."""
    logging.shutdown()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError):
            pass
    os._exit(code)

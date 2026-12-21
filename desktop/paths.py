"""Where the app keeps the user's data. No Django: used before it starts."""
import os
import re
import sys
from pathlib import Path

NAME = "Settlement Simulator"
VARIABLE = "SETTLEMENT_SIMULATOR_DATA"  # another folder, for tests and for keeping two apart
ROOT = Path(__file__).resolve().parent.parent  # the project, or the program's own files


def data_dir():
    """The folder for programs' data of this user. Not Documents: that is often
    copied to the cloud while in use, which can damage a database."""
    if os.environ.get(VARIABLE):
        return Path(os.environ[VARIABLE]).resolve()
    home = Path.home()
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / NAME
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / NAME
    return Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "settlement-simulator"


def database():
    return data_dir() / "settlements.sqlite3"


def app_version():
    """The newest version in the patch notes."""
    text = (ROOT / "PATCHNOTES.md").read_text(encoding="utf-8")
    found = re.search(r"^## (\d+\.\d+\.\d+)", text, re.MULTILINE)
    return found[1] if found else "0"

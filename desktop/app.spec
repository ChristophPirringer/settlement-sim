# The recipe for the program (PyInstaller), from the project folder:
#   python -m PyInstaller desktop/app.spec --noconfirm
# It ends up in dist/. See docs/desktop-app.md.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from desktop.paths import NAME, app_version

APPS = ["accounts", "core", "rules", "world", "desktop"]

# PyInstaller adds what it finds for Django by itself, a db.sqlite3 in the
# project folder included: private() below keeps such files out.
datas = [
    (str(ROOT / "static"), "static"),
    (str(ROOT / "templates"), "templates"),
    (str(ROOT / "rules" / "data" / "srd"), "rules/data/srd"),
    (str(ROOT / "desktop" / "icon.png"), "desktop"),
    (str(ROOT / "PATCHNOTES.md"), "."),
    (str(ROOT / "LICENSE"), "."),
]
datas += [(str(ROOT / app / "templates"), f"{app}/templates") for app in APPS if (ROOT / app / "templates").exists()]
datas += copy_metadata("django-allauth")  # it asks for its own version
hidden = ["config.settings", "config.urls", "whitenoise.middleware", "tkinter"]
for app in [*APPS, "engine"]:
    hidden += collect_submodules(app)
for package in ("django", "allauth", "tzdata"):
    datas += collect_data_files(package)
for package in ("django.contrib", "django.core.management", "django.db.backends.sqlite3", "django.template",
                "django.templatetags", "allauth.account", "allauth.core", "allauth.templatetags", "allauth.utils"):
    hidden += collect_submodules(package)

analysis = Analysis(
    [str(ROOT / "desktop" / "__main__.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hidden,
    excludes=["pytest", "_pytest", "xdist", "matplotlib", "pygments", "IPython", "setuptools", "pip"],
)


def private(target):
    """Files of whoever builds it, which must never reach anyone else."""
    parts = Path(target.replace("\\", "/")).parts
    return "private" in parts or parts[-1].startswith(".env") or any(
        word in parts[-1] for word in (".sqlite3", "secret.key"))


analysis.datas = [entry for entry in analysis.datas if not private(entry[0])]
analysis.binaries = [entry for entry in analysis.binaries if not private(entry[0])]
exe = EXE(
    PYZ(analysis.pure), analysis.scripts, [], exclude_binaries=True, name=NAME, console=False, upx=False,
    icon=str(ROOT / "desktop" / ("icon.icns" if sys.platform == "darwin" else "icon.ico")),
)
folder = COLLECT(exe, analysis.binaries, analysis.datas, upx=False, name=NAME)
if sys.platform == "darwin":
    BUNDLE(
        folder, name=f"{NAME}.app", icon=str(ROOT / "desktop" / "icon.icns"),
        bundle_identifier="io.github.christophpirringer.settlement-sim", version=app_version(),
        info_plist={"NSHighResolutionCapable": True},
    )

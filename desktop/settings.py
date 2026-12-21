"""The settings of the app: the project's own (config/settings.py), with the
data in the user's folder, no .env file and no emails."""
import os
import secrets

from .paths import data_dir, database


def _secret_key():
    """Made on the first start and kept, so people stay logged in."""
    path = data_dir() / "secret.key"
    try:
        key = path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        key = ""
    if len(key) < 50:
        key = secrets.token_urlsafe(50)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Only this user may read it (on Windows the folder sees to that).
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            file.write(key)
    return key


os.environ["SECRET_KEY"] = _secret_key()  # goes before a developer's .env

from config.settings import *  # noqa: E402, F401, F403
from config.settings import DATABASES, INSTALLED_APPS, MIDDLEWARE  # noqa: E402

DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]  # the server listens to this computer only
ROOT_URLCONF = "desktop.urls"
INSTALLED_APPS = ["desktop", *INSTALLED_APPS]
MIDDLEWARE = [
    MIDDLEWARE[0], "whitenoise.middleware.WhiteNoiseMiddleware", *MIDDLEWARE[1:],
    "desktop.middleware.FirstStart",
]
DATABASES = {"default": {**DATABASES["default"], "NAME": database()}}
CHARACTER_SHEET_PDF = data_dir() / "character-sheet.pdf"

# WhiteNoise serves the static files from where they are: no collectstatic.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = False

# Names of their own: cookies are shared by all ports of a computer, also with
# a developer's server.
SESSION_COOKIE_NAME = "settlement_simulator_session"
CSRF_COOKIE_NAME = "settlement_simulator_csrf"
SESSION_COOKIE_AGE = 365 * 24 * 3600

# No mail goes out, so nobody has to confirm an address or give one.
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_SIGNUP_FIELDS = ["username*", "email", "password1*", "password2*"]
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"line": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"file": {
        "class": "logging.handlers.RotatingFileHandler", "filename": data_dir() / "log.txt", "encoding": "utf-8",
        "maxBytes": 1_000_000, "backupCount": 1, "formatter": "line", "delay": True}},
    "root": {"handlers": ["file"], "level": "WARNING"},
    "loggers": {"desktop": {"level": "INFO"}},
}

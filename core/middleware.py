"""The visitor's own time zone."""
import zoneinfo

from django.utils import timezone


class BrowserTimeZone:
    """Dates and times are shown and entered in the time zone of the
    visitor's browser: the script in templates/base.html puts its name (for
    example Europe/Vienna) into the "timezone" cookie. Without one, or with
    nonsense in it, settings.TIME_ZONE counts."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            zone = zoneinfo.ZoneInfo(request.COOKIES["timezone"].replace("%2F", "/"))
        except (KeyError, ValueError, OSError):  # unknown names raise a KeyError
            return self.get_response(request)
        with timezone.override(zone):
            return self.get_response(request)

"""Before anyone has an account, every page leads to the first-start page."""
from django.shortcuts import redirect

from .views import has_admin


class FirstStart:
    def __init__(self, get_response):
        self.get_response = get_response
        self.ready = False

    def __call__(self, request):
        self.ready = self.ready or has_admin()
        if not self.ready and not request.path.startswith("/desktop/"):
            return redirect("desktop:first_start")
        return self.get_response(request)

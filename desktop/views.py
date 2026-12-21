"""The pages only the app has."""
import threading

from django.contrib.auth import get_user_model, login
from django.contrib.auth.forms import UserCreationForm
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from .launcher import SIGN
from .paths import app_version

_one_at_a_time = threading.Lock()


class AdminForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username",)


def has_admin():
    return get_user_model().objects.filter(is_superuser=True, is_active=True).exists()


def first_start(request):
    """The first account, which is the superadmin. Closed once there is one."""
    with _one_at_a_time:
        if has_admin():
            return redirect("core:home")
        form = AdminForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            user = form.save(commit=False)
            user.is_staff = user.is_superuser = True
            user.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("core:home")
    return render(request, "desktop/first_start.html", {"form": form})


@require_GET
def alive(request):
    """How a second start recognizes that the app already runs."""
    return JsonResponse({"app": SIGN, "version": app_version()})


def forgotten_password(request):
    return render(request, "desktop/forgotten_password.html")

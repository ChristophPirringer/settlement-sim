from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from .forms import UserSettingsForm
from .models import UserSettings


@login_required
def settings_page(request):
    # get_or_create: the first visit creates the row with the defaults.
    user_settings, _created = UserSettings.objects.get_or_create(user=request.user)

    if request.method == "POST":
        form = UserSettingsForm(request.POST, instance=user_settings)
        if form.is_valid():
            form.save()
            messages.success(request, _("Settings saved."))
            # Redirect after a successful POST, so F5 cannot submit it twice.
            return redirect("accounts:settings")
    else:
        form = UserSettingsForm(instance=user_settings)
    return render(request, "accounts/settings.html", {"form": form})
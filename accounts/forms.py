from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import Invite, UserSettings


class InviteSignupForm(forms.Form):
    """Extra field added to allauth's signup form."""

    # gettext_lazy marks the text as translatable, like {% trans %} in templates.
    invite_code = forms.CharField(label=_("Invite code"), max_length=32)

    def clean_invite_code(self):
        """Django calls clean_<fieldname> automatically during validation.
        Raising ValidationError shows the message next to the field."""
        code = self.cleaned_data["invite_code"].strip()
        if not Invite.objects.filter(code=code, used_by__isnull=True).exists():
            raise forms.ValidationError(
                _("This invite code is invalid or has already been used.")
            )
        return code

    def signup(self, request, user):
        """Allauth calls this after the new user was saved.
        We mark the invite as used, so it cannot be used twice. The filter
        includes used_by__isnull=True so a code can only be claimed once,
        even if two people submit it at nearly the same moment."""
        Invite.objects.filter(
            code=self.cleaned_data["invite_code"], used_by__isnull=True
        ).update(used_by=user, used_at=timezone.now())


class UserSettingsForm(forms.ModelForm):
    class Meta:
        model = UserSettings
        # An explicit list: only these fields can be set from the form.
        fields = ["ability_method"]
        widgets = {"ability_method": forms.RadioSelect}
        labels = {"ability_method": _("How ability scores are generated")}
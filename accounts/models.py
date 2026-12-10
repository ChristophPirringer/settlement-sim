import secrets

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


def generate_invite_code():
    """Create a random, hard-to-guess code, e.g. 'k3JzP9wQx1Lm'.
    Uses the same secure generator as our SECRET_KEY."""
    return secrets.token_urlsafe(9)


class Invite(models.Model):
    """A one-time code that allows exactly one person to sign up."""

    # unique=True: the database itself refuses duplicate codes.
    code = models.CharField(max_length=32, unique=True, default=generate_invite_code)

    # Free text for the admin's own reference, e.g. "for Anna".
    note = models.CharField(max_length=100, blank=True)

    # Who created the invite. SET_NULL: if that admin's account is ever
    # deleted, the invite row stays, with this field emptied.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="invites_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    # Both stay empty (NULL) until someone signs up with this code.
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="invite_used",
    )
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        # How an invite is shown in the admin lists.
        return f"{self.code} ({self.note or 'no note'})"


class AbilityMethod(models.TextChoices):
    # The stored values must match engine/abilities.py.
    NPC_ARRAY = "npc_array", _(
        "Fixed arrays from the DMG (NPC classes 13, 12, 11, 10, 9, 8; PC classes 15, 14, 13, 12, 10, 8)"
    )
    ROLL_3D6 = "3d6", _("Roll 3d6 six times (harsh: most people are average)")
    ROLL_4D6 = "4d6", _("Roll 4d6 six times and drop the lowest die (heroic)")


class UserSettings(models.Model):
    """A user's own generator settings, separate from any settlement."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="generator_settings",
    )
    ability_method = models.CharField(
        max_length=12, choices=AbilityMethod.choices, default=AbilityMethod.NPC_ARRAY
    )

    def __str__(self):
        return f"Settings of {self.user}"


def ability_method_for(user):
    """The ability method a user has chosen; the default if they never visited
    the settings page. Does not create anything."""
    chosen = UserSettings.objects.filter(user=user).values_list("ability_method", flat=True).first()
    return chosen or AbilityMethod.NPC_ARRAY.value
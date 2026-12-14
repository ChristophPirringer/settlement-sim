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

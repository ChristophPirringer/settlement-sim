"""Accounts as the window handles them: a forgotten password cannot be mailed."""
from django.utils.translation import gettext as _


def usernames():
    from django.contrib.auth import get_user_model
    return list(get_user_model().objects.filter(is_active=True).order_by("-is_superuser", "username").values_list(
        "username", flat=True))


def set_password(username, first, second):
    """Give an account a new password. Returns what is wrong, "" if it is set."""
    from django.contrib.auth import get_user_model
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    if first != second:
        return _("The two passwords are not the same.")
    user = get_user_model().objects.get(username=username)
    try:
        validate_password(first, user)
    except ValidationError as error:
        return "\n".join(error.messages)
    user.set_password(first)
    user.save(update_fields=["password"])
    return ""

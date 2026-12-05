from django.apps import AppConfig
from django.db.models.signals import post_migrate


def ensure_roles(sender, **kwargs):
    """Create the role groups and give them their permissions.

    Safe to run any number of times: it only adds what is missing.
    Permissions of other apps may not exist yet during the first migrate,
    so we skip missing ones; the handler runs again after every app.
    """
    # Imported here, not at the top: models cannot be imported
    # before Django has finished loading its apps.
    from django.contrib.auth.models import Group, Permission

    from .roles import ROLE_PERMISSIONS

    for group_name, wanted in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        for app_label, codename in wanted:
            permission = Permission.objects.filter(
                content_type__app_label=app_label, codename=codename
            ).first()
            if permission is not None:
                group.permissions.add(permission)


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self):
        # Django calls ready() once at startup. We register our function
        # so that it runs after every "migrate".
        post_migrate.connect(ensure_roles)
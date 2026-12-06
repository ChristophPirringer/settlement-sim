"""Role definitions for the whole project.

Roles are Django groups. This file is the single place where we say which
permissions each group gets. When we add new models in later phases,
we only have to extend this table.
"""

# Group name, used by the code and shown in the admin.
MODERATOR = "Moderator"

# For each group: a list of (app_label, permission_codename) pairs.
# Django names the automatic permissions "<action>_<modelname>".
ROLE_PERMISSIONS = {
    MODERATOR: [
        ("accounts", "add_invite"),
        ("accounts", "change_invite"),
        ("accounts", "view_invite"),
        # Moderators maintain the rules catalog.
        ("rules", "view_source"),
        ("rules", "add_race"),
        ("rules", "change_race"),
        ("rules", "view_race"),
        ("rules", "add_characterclass"),
        ("rules", "change_characterclass"),
        ("rules", "view_characterclass"),
        ("rules", "add_domain"),
        ("rules", "change_domain"),
        ("rules", "view_domain"),
        ("rules", "add_deity"),
        ("rules", "change_deity"),
        ("rules", "view_deity"),
        # Moderators cannot delete anything or touch user accounts.
    ],
}
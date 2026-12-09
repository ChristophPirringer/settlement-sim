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
        ("rules", "add_racialtrait"),
        ("rules", "change_racialtrait"),
        ("rules", "view_racialtrait"),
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
        # Weight rules are edited inline on class and deity pages. Removing a
        # rule in an inline needs delete permission; rules are easy to re-create,
        # so moderators may delete these (and nothing else).
        ("rules", "add_classweightrule"),
        ("rules", "change_classweightrule"),
        ("rules", "delete_classweightrule"),
        ("rules", "view_classweightrule"),
        ("rules", "add_deityweightrule"),
        ("rules", "change_deityweightrule"),
        ("rules", "delete_deityweightrule"),
        ("rules", "view_deityweightrule"),
        # Business types and their weight rules.
        ("rules", "add_businesstype"),
        ("rules", "change_businesstype"),
        ("rules", "view_businesstype"),
        ("rules", "add_businessweightrule"),
        ("rules", "change_businessweightrule"),
        ("rules", "delete_businessweightrule"),
        ("rules", "view_businessweightrule"),
    ],
}
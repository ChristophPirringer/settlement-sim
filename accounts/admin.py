from django.contrib import admin

from .models import Invite


@admin.register(Invite)  # makes the model appear in the admin site
class InviteAdmin(admin.ModelAdmin):
    # Columns shown in the list of invites.
    list_display = ("code", "note", "created_by", "created_at", "used_by")
    # The code is generated for you, and these are filled in automatically.
    readonly_fields = ("code", "created_by", "created_at", "used_by", "used_at")

    def save_model(self, request, obj, form, change):
        # "change" is False when a new invite is being created.
        # Record which admin created it, then save as usual.
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
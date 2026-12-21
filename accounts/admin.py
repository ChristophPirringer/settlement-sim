from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.db import transaction

from world.models import Settlement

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


admin.site.unregister(get_user_model())


@admin.register(get_user_model())
class AccountAdmin(UserAdmin):
    """Django's own, but the settlements go first: only their own deletion
    copes with very large ones (world/models.py, delete_people)."""

    def delete_model(self, request, obj):
        self.delete_queryset(request, get_user_model().objects.filter(pk=obj.pk))

    def delete_queryset(self, request, queryset):
        with transaction.atomic():
            Settlement.objects.filter(owner__in=queryset).delete()
            queryset.delete()

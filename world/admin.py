from django.contrib import admin

from .models import Settlement


@admin.register(Settlement)
class SettlementAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "population", "seed", "updated_at")
    list_filter = ("owner",)
    search_fields = ("name",)
    filter_horizontal = ("dominant_races",)
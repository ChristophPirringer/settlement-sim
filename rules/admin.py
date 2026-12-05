from django.contrib import admin

from .models import Race, Source


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("abbreviation", "name", "is_srd")


@admin.register(Race)
class RaceAdmin(admin.ModelAdmin):
    list_display = ("name", "source", "size", "level_adjustment", "is_active")
    # Filter sidebar on the right of the list.
    list_filter = ("source", "size", "is_active")
    search_fields = ("name",)
    # While typing the name, the slug field fills itself in.
    prepopulated_fields = {"slug": ("name",)}
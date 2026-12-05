from django.contrib import admin

from .models import CharacterClass, Race, Source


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

@admin.register(CharacterClass)
class CharacterClassAdmin(admin.ModelAdmin):
    list_display = ("name", "class_type", "hit_die", "bab_progression", "base_weight", "source")
    list_filter = ("class_type", "source", "is_active")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
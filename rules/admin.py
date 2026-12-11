from django.contrib import admin

from .models import (
    BusinessType,
    BusinessWeightRule,
    CharacterClass,
    ClassWeightRule,
    Deity,
    DeityWeightRule,
    Domain,
    Feat,
    Profession,
    Race,
    RacialTrait,
    Source,
    Spell,
)


class ClassWeightRuleInline(admin.TabularInline):
    """Shows a class's weight rules as rows on the class's own page."""

    model = ClassWeightRule
    extra = 1  # one empty row ready for a new rule


class DeityWeightRuleInline(admin.TabularInline):
    model = DeityWeightRule
    extra = 1


class BusinessWeightRuleInline(admin.TabularInline):
    model = BusinessWeightRule
    extra = 1


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("abbreviation", "name", "is_srd")


@admin.register(Race)
class RaceAdmin(admin.ModelAdmin):
    list_display = ("name", "source", "size", "base_weight", "level_adjustment", "is_active")
    list_filter = ("source", "size", "is_active")
    filter_horizontal = ("traits",)
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(CharacterClass)
class CharacterClassAdmin(admin.ModelAdmin):
    list_display = ("name", "class_type", "hit_die", "bab_progression", "base_weight", "level_ratio", "source")
    list_filter = ("class_type", "source", "is_active")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ClassWeightRuleInline]


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ("name", "source", "is_active")
    list_filter = ("source", "is_active")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Spell)
class SpellAdmin(admin.ModelAdmin):
    list_display = ("name", "school", "subschool", "casting_time", "source", "is_active")
    list_filter = ("school", "source", "is_active")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Feat)
class FeatAdmin(admin.ModelAdmin):
    list_display = ("name", "prerequisites_text", "fighter_bonus", "source", "is_active")
    list_filter = ("fighter_bonus", "source", "is_active")
    search_fields = ("name", "benefit")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Deity)
class DeityAdmin(admin.ModelAdmin):
    list_display = ("name", "rank", "alignment", "worship_style", "base_weight", "source", "is_active")
    list_filter = ("rank", "alignment", "worship_style", "source", "domains", "is_active")
    search_fields = ("name", "portfolio")
    prepopulated_fields = {"slug": ("name",)}
    # Shows the many-to-many choice as two side-by-side lists with a search box.
    filter_horizontal = ("domains",)
    inlines = [DeityWeightRuleInline]


@admin.register(BusinessType)
class BusinessTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "support_value", "basic_from", "source", "is_active")
    list_filter = ("source", "basic_from", "is_active")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("professions",)
    inlines = [BusinessWeightRuleInline]


@admin.register(Profession)
class ProfessionAdmin(admin.ModelAdmin):
    list_display = ("name", "abilities", "skills", "source", "is_active")
    list_filter = ("source", "is_active", "business_types")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(RacialTrait)
class RacialTraitAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "source", "is_active")
    list_filter = ("kind", "source", "is_active")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
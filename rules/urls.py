from django.urls import path

from . import editor_views, views

app_name = "rules"

urlpatterns = [
    path("races/", views.race_list, name="race_list"),
    path("races/<slug:slug>/", views.race_detail, name="race_detail"),
    path("classes/", views.class_list, name="class_list"),
    path("classes/<slug:slug>/", views.class_detail, name="class_detail"),
    path("classes/<slug:slug>/spells/", views.class_spells, name="class_spells"),
    path("spells/", views.spell_list, name="spell_list"),
    path("spells/<slug:slug>/", views.spell_detail, name="spell_detail"),
    path("feats/", views.feat_list, name="feat_list"),
    path("feats/<slug:slug>/", views.feat_detail, name="feat_detail"),
    path("equipment/", views.item_list, name="item_list"),
    path("equipment/personal-items/", views.personal_item_list, name="personal_item_list"),
    path("equipment/<slug:slug>/", views.item_detail, name="item_detail"),
    path("domains/", views.domain_list, name="domain_list"),
    path("domains/<slug:slug>/", views.domain_detail, name="domain_detail"),
    path("deities/", views.deity_list, name="deity_list"),
    path("deities/<slug:slug>/", views.deity_detail, name="deity_detail"),
    path("roles/", views.role_list, name="role_list"),
    path("roles/<slug:slug>/", views.role_detail, name="role_detail"),
    path("businesses/", views.business_list, name="business_list"),
    path("businesses/<slug:slug>/", views.business_detail, name="business_detail"),
    path("resources/", views.resource_list, name="resource_list"),
    path("guilds/", views.guild_list, name="guild_list"),
    path("diseases/", views.disease_list, name="disease_list"),
    path("familiars/", views.familiar_list, name="familiar_list"),
    path("personalities/", views.personality_list, name="personality_list"),
    path("resources/<slug:slug>/", views.resource_detail, name="resource_detail"),
    path("districts/", views.district_type_list, name="district_type_list"),
    path("districts/<slug:slug>/", views.district_type_detail, name="district_type_detail"),
    path("license/", views.license_page, name="license"),
    # The rules editor (superadmin only).
    path("editor/", editor_views.editor_index, name="editor_index"),
    path("editor/reset/", editor_views.reset_confirm, name="reset_confirm"),
    path("editor/settings/", editor_views.settings_edit, name="settings_edit"),
    path("editor/reset/run/", editor_views.reset_run, name="reset_run"),
    path("editor/<str:kind>/", editor_views.editor_list, name="editor_list"),
    path("editor/<str:kind>/add/", editor_views.editor_edit, name="editor_add"),
    path("editor/<str:kind>/<int:pk>/", editor_views.editor_edit, name="editor_edit"),
    path("editor/<str:kind>/<int:pk>/delete/", editor_views.editor_delete, name="editor_delete"),
]

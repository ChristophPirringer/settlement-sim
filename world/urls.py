from django.urls import path

from . import district_views, role_views, sheet_views, transfer_views, views

app_name = "world"

urlpatterns = [
    path("", views.settlement_list, name="settlement_list"),
    path("new/", views.settlement_create, name="settlement_create"),
    path("import/", transfer_views.settlement_import, name="settlement_import"),
    # <int:pk> accepts only whole numbers, e.g. /settlements/5/
    path("<int:pk>/", views.settlement_detail, name="settlement_detail"),
    path("<int:pk>/edit/", views.settlement_edit, name="settlement_edit"),
    path("<int:pk>/delete/", views.settlement_delete, name="settlement_delete"),
    path("<int:pk>/export/", transfer_views.settlement_export, name="settlement_export"),
    path("<int:pk>/import/", transfer_views.import_into_settlement, name="import_into_settlement"),
    path("<int:pk>/people/export/", transfer_views.people_export, name="people_export"),
    path("<int:pk>/people/", views.person_list, name="person_list"),
    path("<int:pk>/people/generate/", views.people_generate, name="people_generate"),
    path("<int:pk>/people/generate/progress/", views.people_generate_progress,
         name="people_generate_progress"),
    # One person by their number (index + 1), light records included.
    path("<int:pk>/people/<int:number>/", views.person_detail, name="person_detail"),
    path("<int:pk>/people/<int:number>/edit/", sheet_views.person_edit, name="person_edit"),
    path("<int:pk>/people/<int:number>/sheet.pdf", views.person_sheet_pdf, name="person_sheet_pdf"),
    path("<int:pk>/people/<int:number>/export/", transfer_views.person_export, name="person_export"),
    path("<int:pk>/map/", district_views.town_map, name="town_map"),
    path("<int:pk>/map/building/<int:index>/", district_views.map_building, name="map_building"),
    path("<int:pk>/districts/", district_views.district_list, name="district_list"),
    path("<int:pk>/districts/<int:number>/", district_views.district_detail, name="district_detail"),
    path("<int:pk>/districts/<int:number>/edit/", district_views.district_edit, name="district_edit"),
    path("<int:pk>/people/<int:number>/move/", district_views.household_move, name="household_move"),
    path("<int:pk>/roles/", role_views.role_list, name="role_list"),
    path("<int:pk>/roles/<int:office_id>/edit/", role_views.office_edit, name="office_edit"),
    path("<int:pk>/businesses/", views.business_list, name="business_list"),
    path("<int:pk>/businesses/export/", transfer_views.businesses_export, name="businesses_export"),
    path("<int:pk>/businesses/<int:business_id>/", views.business_detail, name="business_detail"),
    path("<int:pk>/businesses/<int:business_id>/export/", transfer_views.business_export,
         name="business_export"),
    path("<int:pk>/businesses/<int:business_id>/edit/", sheet_views.business_edit,
         name="business_edit"),
]
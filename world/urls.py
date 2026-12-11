from django.urls import path

from . import sheet_views, views

app_name = "world"

urlpatterns = [
    path("", views.settlement_list, name="settlement_list"),
    path("new/", views.settlement_create, name="settlement_create"),
    # <int:pk> accepts only whole numbers, e.g. /settlements/5/
    path("<int:pk>/", views.settlement_detail, name="settlement_detail"),
    path("<int:pk>/edit/", views.settlement_edit, name="settlement_edit"),
    path("<int:pk>/delete/", views.settlement_delete, name="settlement_delete"),
    path("<int:pk>/people/", views.person_list, name="person_list"),
    path("<int:pk>/people/generate/", views.people_generate, name="people_generate"),
    # One person by their number (index + 1), light records included.
    path("<int:pk>/people/<int:number>/", views.person_detail, name="person_detail"),
    path("<int:pk>/people/<int:number>/edit/", sheet_views.person_edit, name="person_edit"),
    path("<int:pk>/businesses/", views.business_list, name="business_list"),
    path("<int:pk>/businesses/<int:business_id>/", views.business_detail, name="business_detail"),
    path("<int:pk>/businesses/<int:business_id>/edit/", sheet_views.business_edit,
         name="business_edit"),
]
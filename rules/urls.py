from django.urls import path

from . import views

app_name = "rules"

urlpatterns = [
    path("races/", views.race_list, name="race_list"),
    path("races/<slug:slug>/", views.race_detail, name="race_detail"),
    path("classes/", views.class_list, name="class_list"),
    path("classes/<slug:slug>/", views.class_detail, name="class_detail"),
    path("deities/", views.deity_list, name="deity_list"),
    path("deities/<slug:slug>/", views.deity_detail, name="deity_detail"),
]
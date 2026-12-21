from django.urls import include, path

from . import views

desktop = ([
    path("start/", views.first_start, name="first_start"),
    path("alive/", views.alive, name="alive"),
], "desktop")

urlpatterns = [
    path("desktop/", include(desktop)),
    # In place of allauth's page, which would send an email.
    path("accounts/password/reset/", views.forgotten_password),
    path("", include("config.urls")),
]

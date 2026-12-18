from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("tutorial/", views.tutorial_index, name="tutorial"),
    path("tutorial/example/", views.tutorial_example, name="tutorial_example"),
    path("tutorial/<slug:slug>/", views.tutorial_chapter, name="tutorial_chapter"),
]

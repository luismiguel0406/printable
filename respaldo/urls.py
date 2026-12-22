from django.urls import path

from . import views

app_name = "respaldo"
urlpatterns = [path("", views.inicio, name="inicio"), path("avance/", views.avance, name="avance")]

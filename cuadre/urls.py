from django.urls import path

from . import views

app_name = "cuadre"
urlpatterns = [path("", views.config, name="config")]

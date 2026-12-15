from django.urls import path

from . import views

app_name = "paypal"
urlpatterns = [
    path("", views.config, name="config"),
    path("transacciones/<int:pk>/plataforma/", views.asignar, name="asignar"),
]

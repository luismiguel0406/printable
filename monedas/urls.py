from django.urls import path

from . import views

app_name = "monedas"
urlpatterns = [
    path("", views.vender, name="vender"),
    path("ventas/<int:pk>/anular/", views.anular, name="anular"),
    path("paquetes/", views.paquetes, name="paquetes"),
    path("paquetes/<int:pk>/", views.paquete_editar, name="paquete_editar"),
    path("paquetes/<int:pk>/activo/", views.paquete_activo, name="paquete_activo"),
]

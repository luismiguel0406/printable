from django.urls import path, register_converter

from documentos.urls_codigo import Codigo

from . import views

register_converter(Codigo, "cod")
app_name = "cartas"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nueva/", views.nueva, name="nueva"),
    path("vista/", views.vista, name="vista"),
    path("empresa/", views.empresa, name="empresa"),
    path("empresa-logo/", views.logo_empresa, name="logo_empresa"),
    path("<cod:pk>/", views.editar, name="editar"),
    path("<cod:pk>/cobrar/", views.cobrar, name="cobrar"),
    path("<cod:pk>/enviar/", views.enviar, name="enviar"),
    path("<cod:pk>/word/", views.descargar_word, name="word"),
    path("<cod:pk>/original/", views.original, name="original"),
    path("<cod:pk>/logo/", views.logo, name="logo"),
    path("cobros/<int:pk>/anular/", views.anular, name="anular"),
    path("precio/", views.precio, name="precio"),
    path("trabajo/<int:pk>/decidir/", views.decidir, name="decidir"),
    path("plantillas/", views.plantillas, name="plantillas"),
    path("plantillas/<int:pk>/borrar/", views.plantilla_borrar, name="plantilla_borrar"),
]

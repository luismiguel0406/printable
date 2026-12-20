from django.urls import path, register_converter

from documentos.urls_codigo import Codigo

from . import views

register_converter(Codigo, "cod")
app_name = "curriculos"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("vista/", views.vista, name="vista"),
    path("autoguardar/", views.autoguardar, name="autoguardar"),
    path("<cod:pk>/", views.editar, name="editar"),
    path("<cod:pk>/enviar/", views.enviar, name="enviar"),
    path("<cod:pk>/descargar/", views.descargar, name="descargar"),
    path("audios/", views.audios_nuevo, name="audios_nuevo"),
    path("<cod:pk>/cobrar/", views.cobrar, name="cobrar"),
    path("cobros/<int:pk>/anular/", views.anular_cobro, name="anular_cobro"),
    path("precios/", views.precios, name="precios"),
    path("trabajo/<int:pk>/decidir/", views.decidir, name="decidir"),
    path("trabajo/<int:pk>/miniatura.png", views.miniatura_trabajo, name="miniatura_trabajo"),
    path("<cod:pk>/descargar-word/", views.descargar_word, name="descargar_word"),
    path("plantillas/", views.plantillas, name="plantillas"),
    path("plantillas/ejemplo.docx", views.plantilla_ejemplo, name="plantilla_ejemplo"),
    path("plantillas/<int:pk>/borrar/", views.plantilla_borrar, name="plantilla_borrar"),
    path("<cod:pk>/audios/", views.audios, name="audios"),
    path("<cod:pk>/ia/", views.ia, name="ia"),
    path("<cod:pk>/ia/aplicar/", views.ia_aplicar, name="ia_aplicar"),
    path("<cod:pk>/ia/descartar/", views.ia_descartar, name="ia_descartar"),
    path("<cod:pk>/foto/", views.foto, name="foto"),
    path("<cod:pk>/original/", views.original, name="original"),
    path("<cod:pk>/audios/<int:t>/quitar/", views.audio_quitar, name="audio_quitar"),
]

from django.urls import path, register_converter

from documentos.urls_codigo import Codigo

from . import views, vistas_audios, vistas_dueno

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
    path("audios/", vistas_audios.audios_nuevo, name="audios_nuevo"),
    path("<cod:pk>/cobrar/", views.cobrar, name="cobrar"),
    path("cobros/<int:pk>/anular/", vistas_dueno.anular_cobro, name="anular_cobro"),
    path("precios/", vistas_dueno.precios, name="precios"),
    path("trabajo/<int:pk>/decidir/", views.decidir, name="decidir"),
    path("trabajo/<int:pk>/miniatura.png", vistas_dueno.miniatura_trabajo, name="miniatura_trabajo"),
    path("<cod:pk>/descargar-word/", views.descargar_word, name="descargar_word"),
    path("plantillas/", vistas_dueno.plantillas, name="plantillas"),
    path("plantillas/ejemplo.docx", vistas_dueno.plantilla_ejemplo, name="plantilla_ejemplo"),
    path("plantillas/<int:pk>/borrar/", vistas_dueno.plantilla_borrar, name="plantilla_borrar"),
    path("<cod:pk>/audios/", vistas_audios.audios, name="audios"),
    path("<cod:pk>/ia/", vistas_audios.ia, name="ia"),
    path("<cod:pk>/ia/aplicar/", vistas_audios.ia_aplicar, name="ia_aplicar"),
    path("<cod:pk>/ia/descartar/", vistas_audios.ia_descartar, name="ia_descartar"),
    path("<cod:pk>/foto/", views.foto, name="foto"),
    path("<cod:pk>/original/", views.original, name="original"),
    path("<cod:pk>/audios/<int:t>/quitar/", vistas_audios.audio_quitar, name="audio_quitar"),
]

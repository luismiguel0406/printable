from django.urls import path

from . import views

app_name = "cartas"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nueva/", views.nueva, name="nueva"),
    path("vista/", views.vista, name="vista"),
    path("empresa/", views.empresa, name="empresa"),
    path("<int:pk>/", views.editar, name="editar"),
    path("<int:pk>/cobrar/", views.cobrar, name="cobrar"),
    path("<int:pk>/enviar/", views.enviar, name="enviar"),
    path("<int:pk>/word/", views.descargar_word, name="word"),
    path("cobros/<int:pk>/anular/", views.anular, name="anular"),
    path("precio/", views.precio, name="precio"),
    path("trabajo/<int:pk>/decidir/", views.decidir, name="decidir"),
    path("plantillas/", views.plantillas, name="plantillas"),
    path("plantillas/<int:pk>/borrar/", views.plantilla_borrar, name="plantilla_borrar"),
]

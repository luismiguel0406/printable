from django.urls import path

from . import copias, hojas_views, views

app_name = "trabajos"
urlpatterns = [
    path("", views.imprimir, name="imprimir"),
    path("hojas/", hojas_views.hojas, name="hojas"),
    path("hojas/<str:lote>/", hojas_views.editar, name="hojas_editar"),
    path("hojas/<str:lote>/foto/<int:n>/", hojas_views.miniatura, name="hojas_foto"),
    path("hojas/<str:lote>/hoja/<int:n>/", hojas_views.vista, name="hojas_vista"),
    path("hojas/<str:lote>/enviar/", hojas_views.enviar, name="hojas_enviar"),
    path("hojas/<str:lote>/quitar/", hojas_views.quitar, name="hojas_quitar"),
    path("trabajos/<int:pk>/estimacion/", views.estimacion, name="estimacion"),
    path("trabajos/<int:pk>/imprimir/", views.confirmar, name="confirmar"),
    path("historial/", views.historial, name="historial"),
    path("historial/por-dia/", views.por_dia, name="por_dia"),
    path("bandeja/", views.bandeja, name="bandeja"),
    path("copias/", copias.copias, name="copias"),
    path("copias/<int:pk>/anular/", copias.anular, name="anular_copia"),
    path("copias/contador/", copias.lectura, name="lectura"),
    path("trabajos/<int:pk>/quitar/", views.quitar, name="quitar"),
    path("bloqueos/<int:pk>/visto/", views.bloqueo_visto, name="bloqueo_visto"),
]

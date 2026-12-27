from django.urls import path

from . import views, vistas_clientes, vistas_dueno, vistas_muro

app_name = "consolas"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("tarjetas/", views.tarjetas, name="tarjetas"),
    path("<int:pk>/iniciar/", views.iniciar, name="iniciar"),
    path("alquiler/<int:pk>/extender/", views.extender, name="extender"),
    path("alquiler/<int:pk>/restar/", views.restar, name="restar"),
    path("alquiler/<int:pk>/pausar/", views.pausar, name="pausar"),
    path("alquiler/<int:pk>/reanudar/", views.reanudar, name="reanudar"),
    path("alquiler/<int:pk>/terminar/", views.terminar, name="terminar"),
    path("alquiler/<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("alquiler/<int:pk>/cliente/", views.asignar, name="asignar"),
    path("ficha/", views.ficha, name="ficha"),
    path("alquiler/<int:pk>/logro/", views.dar_logro, name="dar_logro"),
    path("alquiler/<int:pk>/controles/", views.controles, name="controles"),
    path("muro/", vistas_muro.muro_pantalla, name="muro"),
    path("muro/tv/", vistas_muro.muro_tv, name="muro_tv"),
    path("muro/tv/nuevos/", vistas_muro.muro_tv_nuevos, name="muro_tv_nuevos"),
    path("muro/administrar/", vistas_muro.muro_admin, name="muro_admin"),
    path("muro/logro/nuevo/", vistas_muro.muro_logro, name="muro_logro_nuevo"),
    path("muro/logro/<int:pk>/", vistas_muro.muro_logro, name="muro_logro_editar"),
    path("muro/dado/<int:pk>/anular/", vistas_muro.anular_logro, name="anular_logro"),
    path("clientes/", vistas_clientes.clientes, name="clientes"),
    path("clientes/<int:pk>/", vistas_clientes.cliente, name="cliente"),
    path("clientes/<int:pk>/editar/", vistas_clientes.cliente_editar, name="cliente_editar"),
    path("clientes/<int:pk>/entregada/", vistas_clientes.entregada, name="entregada"),
    path("administrar/", vistas_dueno.administrar, name="administrar"),
    path("<int:pk>/editar/", vistas_dueno.editar, name="editar"),
    path("<int:pk>/activa/", vistas_dueno.activa, name="activa"),
]

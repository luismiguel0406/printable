from django.urls import path

from . import views

app_name = "consolas"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("tarjetas/", views.tarjetas, name="tarjetas"),
    path("<int:pk>/iniciar/", views.iniciar, name="iniciar"),
    path("alquiler/<int:pk>/extender/", views.extender, name="extender"),
    path("alquiler/<int:pk>/restar/", views.restar, name="restar"),
    path("alquiler/<int:pk>/terminar/", views.terminar, name="terminar"),
    path("alquiler/<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("alquiler/<int:pk>/cliente/", views.asignar, name="asignar"),
    path("ficha/", views.ficha, name="ficha"),
    path("alquiler/<int:pk>/logro/", views.dar_logro, name="dar_logro"),
    path("alquiler/<int:pk>/controles/", views.controles, name="controles"),
    path("muro/", views.muro_pantalla, name="muro"),
    path("muro/tv/", views.muro_tv, name="muro_tv"),
    path("muro/tv/nuevos/", views.muro_tv_nuevos, name="muro_tv_nuevos"),
    path("muro/administrar/", views.muro_admin, name="muro_admin"),
    path("muro/logro/nuevo/", views.muro_logro, name="muro_logro_nuevo"),
    path("muro/logro/<int:pk>/", views.muro_logro, name="muro_logro_editar"),
    path("muro/dado/<int:pk>/anular/", views.anular_logro, name="anular_logro"),
    path("clientes/", views.clientes, name="clientes"),
    path("clientes/<int:pk>/", views.cliente, name="cliente"),
    path("clientes/<int:pk>/editar/", views.cliente_editar, name="cliente_editar"),
    path("clientes/<int:pk>/entregada/", views.entregada, name="entregada"),
    path("administrar/", views.administrar, name="administrar"),
    path("<int:pk>/editar/", views.editar, name="editar"),
    path("<int:pk>/activa/", views.activa, name="activa"),
]

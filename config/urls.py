from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views

from config.entrar import FormularioEntrar
from django.contrib.auth.decorators import login_not_required
from django.views.generic import RedirectView
from actualizar import views as actualizar_views
from cartas import views as cartas_views
from documentos import views as documentos_views
from ia import views as ia_views
from django.urls import include, path, re_path
from django.views.static import serve

from . import views
from .primer_uso import primer_uso

urlpatterns = [
    path("admin/", admin.site.urls),
    path("tema/", views.tema, name="tema"),
    path("primer-uso/", primer_uso, name="primer_uso"),
    path("entrar/", auth_views.LoginView.as_view(template_name="entrar.html", authentication_form=FormularioEntrar), name="entrar"),
    path("salir/", auth_views.LogoutView.as_view(next_page="/"), name="salir"),
    path("favicon.ico", login_not_required(RedirectView.as_view(url="/static/favicon.ico", permanent=True))),
    path("perfiles/", include("perfiles.urls")),
    path("tarifas/", include("tarifas.urls")),
    path("impresoras/", include("impresora.urls")),
    path("papeleria/", include("papeleria.urls")),
    path("monedas/", include("monedas.urls")),
    path("paypal/", include("paypal.urls")),
    path("curriculos/", include("curriculos.urls")),
    path("cartas/", include("cartas.urls")),
    path("documentos/", cartas_views.documentos, name="documentos"),
    path("documentos/carpeta/", documentos_views.cambiar_carpeta, name="documentos_carpeta"),
    path("documentos/importar/", documentos_views.importar_viejos, name="documentos_importar"),
    path("documentos/ia/", ia_views.configurar, name="documentos_ia"),
    path("consolas/", include("consolas.urls")),
    path("auditoria/", include("auditoria.urls")),
    path("escanear/", include("escaner.urls")),
    path("cuadre/", include("cuadre.urls")),
    path("actualizar/", actualizar_views.inicio, name="actualizar"),
    path("actualizar/estado/", actualizar_views.estado, name="actualizar_estado"),
    path("respaldo/", include("respaldo.urls")),
    path("", include("trabajos.urls")),
    # App local de un solo usuario: Django sirve estáticos y archivos subidos.
    re_path(r"^static/(?P<path>.*)$", login_not_required(serve), {"document_root": settings.STATIC_ROOT}),
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]

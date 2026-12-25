import mimetypes
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.static import serve

from tarifas.models import Configuracion

# Windows saca los tipos de su registro, que otros programas cambian; con un tipo equivocado el navegador los ignora.
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/javascript", ".js")


def _opciones(campo: str) -> dict:
    return dict(Configuracion._meta.get_field(campo).choices)


@require_POST
def tema(request):
    """Cambia el color (tema) y/o el modo claro u oscuro."""
    cambios = {c: request.POST[c] for c in ("tema", "modo") if request.POST.get(c)}
    if not cambios or any(v not in _opciones(c) for c, v in cambios.items()):
        return HttpResponseBadRequest("Tema o modo desconocido")
    conf = Configuracion.obtener()
    for campo, valor in cambios.items():
        setattr(conf, campo, valor)
    conf.save(update_fields=list(cambios))
    siguiente = request.POST.get("siguiente", "/")
    if not url_has_allowed_host_and_scheme(siguiente, allowed_hosts={request.get_host()}):
        siguiente = "/"
    return redirect(siguiente)


# Dos vistas aparte a propósito: @login_not_required marca la función, y marcar «serve» abría también los archivos
# de los clientes.
@login_not_required
def estaticos(request, path):
    return serve(request, path, document_root=settings.STATIC_ROOT)


def archivos(request, path):
    return serve(request, path, document_root=settings.MEDIA_ROOT)


@login_not_required
def entrar_admin(request):
    """El administrador de Django usa la misma entrada: con el freno de 5 intentos."""
    return redirect(f"{settings.LOGIN_URL}?{urlencode({'next': request.GET.get('next') or '/admin/'}, safe='/')}")

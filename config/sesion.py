"""Cierra la sesión del dueño si se aleja de la caja (revisión de seguridad #4).

El dueño puede cambiar precios y ver ventas: si deja la sesión abierta, un empleado no debe
poder usarla. A los 15 minutos sin actividad hay que volver a entrar. Los refrescos automáticos
(bandeja de impresión, tarjetas de consolas) no cuentan como actividad.
"""

from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponse
from django.shortcuts import redirect
from django.utils import timezone

CLAVE = "ultima_actividad"
REFRESCOS_AUTOMATICOS = {  # id de cada elemento htmx que se refresca solo (lo comprueba test_seguridad_diciembre)
    "bandeja", "tarjetas", "panel-audios-lista", "panel-ia", "estado-ia", "estado-importacion", "muro", "lado"}
SONDEOS = {"/actualizar/estado/", "/respaldo/avance/"}


def _es_automatico(request) -> bool:
    return request.path in SONDEOS or (request.method == "GET" and request.headers.get("HX-Trigger") in REFRESCOS_AUTOMATICOS)


class InactividadDuenoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, "user", None)
        if usuario is not None and usuario.is_authenticated and usuario.is_superuser:
            ahora = timezone.now().timestamp()
            ultima = request.session.get(CLAVE)
            if ultima is not None and ahora - ultima > settings.INACTIVIDAD_DUENO_SEGUNDOS:
                logout(request)
                destino = f"{settings.LOGIN_URL}?next={quote(request.get_full_path())}"
                if request.headers.get("HX-Request"):
                    respuesta = HttpResponse(status=204)
                    respuesta["HX-Redirect"] = destino
                    return respuesta
                return redirect(destino)
            if ultima is None or not _es_automatico(request):
                request.session[CLAVE] = ahora
        return self.get_response(request)

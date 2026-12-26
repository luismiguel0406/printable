from functools import lru_cache

from actualizar.servicio import version_actual
from tarifas.models import Configuracion


def tema(request):
    try:
        conf = Configuracion.obtener()
        actual, modo = conf.tema, conf.modo
    except Exception:  # base sin migrar
        actual, modo = "cian", "oscuro"
    return {"tema": actual, "modo": modo, "temas": Configuracion._meta.get_field("tema").choices}


def alertas(request):
    """Cantidad de alertas de auditoría sin revisar (banner rojo en todas las pantallas)."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    try:
        from auditoria.servicios import pendientes

        return {"alertas_pendientes": pendientes()}
    except Exception:  # base sin migrar
        return {}


def version(request):
    """Al dueño: qué versión tiene y si hay una nueva (barra lateral)."""
    if not getattr(request, "user", None) or not request.user.is_superuser:
        return {}
    try:
        from actualizar.servicio import disponible

        nueva = disponible()
        return {"version_printable": version_actual(), "version_nueva": nueva.version if nueva else ""}
    except Exception:  # base sin migrar
        return {}


@lru_cache
def version_estaticos() -> str:
    return version_actual()


def estaticos(request):
    """Va en la dirección de los estilos y programas: con una versión nueva el navegador no puede usar los guardados."""
    return {"v": version_estaticos()}

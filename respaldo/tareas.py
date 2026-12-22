"""El respaldo diario, en un hilo del propio Printable.

Corre en la sesión de Windows (no en el servicio SYSTEM) porque solo así se ve la unidad de Google Drive (G:).
"""

import logging
import threading
import time
from datetime import datetime, timedelta

from django.utils import timezone

from . import copiar
from .models import ConfigRespaldo

log = logging.getLogger(__name__)
REINTENTO = timedelta(minutes=10)
ATRASO = timedelta(hours=36)
CADA = 30  # segundos
_candado = threading.Lock()
haciendo = ""  # "respaldo", "restaurar" o ""


def toca(cfg: ConfigRespaldo, ahora) -> bool:
    if not cfg.ruta or cfg.por_decidir:
        return False
    if cfg.ultimo_error and cfg.ultimo_intento and ahora - cfg.ultimo_intento < REINTENTO:
        return False
    local = timezone.localtime(ahora)
    dia = local.date() if local.time() >= cfg.hora else local.date() - timedelta(days=1)
    return cfg.ultimo_ok is None or cfg.ultimo_ok < timezone.make_aware(datetime.combine(dia, cfg.hora))


def _con_candado(que: str, funcion, *args) -> bool:
    global haciendo
    from django.db import connection

    if not _candado.acquire(blocking=False):
        return False
    haciendo = que
    try:
        funcion(*args)
    except copiar.ErrorRespaldo as e:
        log.warning("Respaldo (%s): %s", que, e)
    except Exception as e:
        log.exception("Error inesperado (%s)", que)
        campo = "restaurado" if que == "restaurar" else "ultimo_error"
        ConfigRespaldo.objects.filter(pk=1).update(ultimo_intento=timezone.now(),
                                                   **{campo: f"No se pudo terminar ({type(e).__name__}). Revisa el registro."})
    finally:
        haciendo = ""
        _candado.release()
        if threading.current_thread().name.startswith("respaldo"):
            connection.close()
    return True


def tick(ahora=None) -> None:
    ahora = ahora or timezone.now()
    if toca(ConfigRespaldo.cargar(), ahora):
        _con_candado("respaldo", copiar.respaldar, ahora)


def lanzar(que: str, funcion, *args) -> bool:
    """Lo que pide el dueño en la pantalla, sin hacerlo esperar."""
    global haciendo
    if haciendo:
        return False
    haciendo = que
    threading.Thread(target=_con_candado, args=(que, funcion, *args), name="respaldo-pedido", daemon=True).start()
    return True


def _hilo() -> None:
    from django.db import close_old_connections

    while True:
        close_old_connections()
        try:
            tick()
        except Exception:
            log.exception("Error en el respaldo diario")
        time.sleep(CADA)


def iniciar() -> None:
    threading.Thread(target=_hilo, name="respaldo-diario", daemon=True).start()


def alerta(ahora=None) -> str:
    """Para el correo del cuadre: solo si está activado y lleva más de un día sin hacerse."""
    from cuadre.correo import fecha_larga

    ahora = ahora or timezone.now()
    cfg = ConfigRespaldo.cargar()
    desde = cfg.ultimo_ok or cfg.creado
    if not cfg.ruta or not desde or ahora - desde < ATRASO:
        return ""
    cuando = f"desde el {fecha_larga(timezone.localtime(desde).date())}" if cfg.ultimo_ok else "todavía ni una vez"
    return f"El respaldo no se hace {cuando}. {cfg.ultimo_error}".strip()

"""Tareas que Printable repite solo mientras está abierto (respaldo, limpieza, buscar versión nueva)."""

import logging
import threading
import time

log = logging.getLogger(__name__)


def _repetir(nombre: str, cada: float, tarea) -> None:
    from django.db import close_old_connections

    while True:
        close_old_connections()
        try:
            tarea()
        except Exception:
            log.exception("Error en la tarea «%s»", nombre)
        time.sleep(cada)


def repetir(nombre: str, cada: float, tarea) -> None:
    """Corre `tarea` ya y luego cada tantos segundos; un error se anota y no la detiene."""
    threading.Thread(target=_repetir, args=(nombre, cada, tarea), name=nombre, daemon=True).start()

"""Vigilante de Printable que corre como SYSTEM (tarea programada «Printable\\Vigilante»).

Cancela lo que se mande directo a una impresora real y deja el latido y la auditoría de lo que
Windows imprimió por fuera. Una cuenta estándar de Windows no puede detenerlo.
Uso: pythonw.exe vigilante_servicio.py
"""

import logging
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

INTERVALO = 10  # segundos entre revisiones (latido y programas de escaneo abiertos)
MUTEX = "Global\\PrintableVigilante"

log = logging.getLogger("printable.vigilante")


class LimpiezaDiaria:
    """Borra los archivos viejos de clientes una vez al día (al arrancar y luego cada 24 h)."""

    CADA = 24 * 60 * 60

    def __init__(self):
        self.ultima: float | None = None

    def quizas(self, ahora: float) -> None:
        if self.ultima is not None and ahora - self.ultima < self.CADA:
            return
        self.ultima = ahora
        from config import retencion

        try:
            retencion.limpiar()
        except Exception:
            log.exception("Error borrando archivos viejos")


def preparar_entorno() -> None:
    os.environ.setdefault("PRINTABLE_DATOS", str(Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Printable"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("PRINTABLE_LOG", "vigilante.log")


def instancia_unica():
    """Devuelve el mutex si este es el único vigilante; None si ya hay otro corriendo."""
    import win32api
    import win32event
    import winerror

    mutex = win32event.CreateMutex(None, False, MUTEX)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return mutex


def hilo_ia() -> None:
    """Gemini (audios y «Llenar con IA») en su propio hilo: una llamada lenta no frena la auditoría."""
    from django.db import close_old_connections

    from ia import tareas

    while True:
        close_old_connections()
        try:
            tareas.tick()
        except Exception:
            log.exception("Error con la IA (Gemini)")
        time.sleep(5)


def main() -> int:
    preparar_entorno()
    mutex = instancia_unica()
    if mutex is None:
        return 0
    import django

    django.setup()
    from django.conf import settings
    from django.db import close_old_connections

    from auditoria.motor import Auditor, leer_windows
    from auditoria.programas import listar_procesos_windows
    from trabajos.vigilancia import Vigilante

    log.info("Vigilante iniciado (pid %s)", os.getpid())
    Vigilante(settings.CARPETA_ENTRADA).iniciar(colas=True, carpeta=False)
    import threading

    threading.Thread(target=hilo_ia, name="ia", daemon=True).start()
    auditor = Auditor(leer_windows, procesos=listar_procesos_windows)
    arrancado = False
    limpieza = LimpiezaDiaria()
    while True:
        close_old_connections()
        limpieza.quizas(time.time())
        try:
            from cuadre import correo, secreto

            secreto.absorber_pendiente()
            correo.tick()
        except Exception:
            log.exception("Error con el cuadre por correo")
        try:
            from paypal import sincronizar

            sincronizar.tick()
        except Exception:
            log.exception("Error con PayPal")
        try:
            if not arrancado:
                auditor.arrancar()
                arrancado = True
            else:
                auditor.ciclo()
        except Exception:
            log.exception("Error en la auditoría")
        time.sleep(INTERVALO)


if __name__ == "__main__":
    sys.exit(main())

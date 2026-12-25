"""Borra los archivos de los clientes después de un tiempo (revisión de seguridad #6).

Cédulas, contratos y fotos no deben quedarse para siempre en la PC del negocio. Se borran los
archivos; el historial (qué se imprimió, cuánto se cobró) se queda intacto para la caja.
"""

import logging
import threading
import time
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

log = logging.getLogger(__name__)


def _es_de_printable(p: Path) -> bool:
    """Solo se borra dentro de las carpetas de Printable, diga lo que diga la base de datos."""
    from documentos.carpeta import raiz

    real = p.resolve()
    return any(Path(c).resolve() in real.parents for c in (settings.MEDIA_ROOT, settings.CARPETA_ESCANEOS, raiz()))


def _borrar(ruta) -> int:
    try:
        p = Path(ruta)
        if ruta and p.is_file():
            if not _es_de_printable(p):
                log.warning("No se borra %s: está fuera de las carpetas de Printable", ruta)
                return 0
            p.unlink()
            return 1
    except OSError as e:
        log.warning("No se pudo borrar %s: %s", ruta, e)
    return 0


def _quitar_vacias(carpeta: Path) -> None:
    for sub in sorted((d for d in carpeta.rglob("*") if d.is_dir()), key=lambda d: len(d.parts), reverse=True):
        try:
            sub.rmdir()  # solo si quedó vacía
        except OSError:
            pass


class LimpiezaDiaria:
    """Una vez al día: al arrancar Printable y luego cada 24 h. Con el usuario de Windows, no con permisos de sistema."""

    CADA = 24 * 60 * 60

    def __init__(self):
        self.ultima: float | None = None

    def quizas(self, ahora: float) -> None:
        if self.ultima is not None and ahora - self.ultima < self.CADA:
            return
        self.ultima = ahora
        try:
            limpiar()
        except Exception:
            log.exception("Error borrando archivos viejos")


def _hilo() -> None:
    from django.db import close_old_connections

    limpieza = LimpiezaDiaria()
    while True:
        close_old_connections()
        limpieza.quizas(time.time())
        time.sleep(600)


def iniciar() -> None:
    threading.Thread(target=_hilo, name="limpieza-diaria", daemon=True).start()


def limpiar(dias: int | None = None) -> int:
    """Borra los archivos de más de `dias` días. Devuelve cuántos archivos borró."""
    from escaner.models import Escaneo, PaginaEscaneada
    from trabajos.models import Trabajo

    dias = settings.DIAS_RETENCION if dias is None else dias
    limite = timezone.now() - timedelta(days=dias)
    borrados = 0

    for t in Trabajo.objects.filter(creado__lt=limite).exclude(archivo="", ruta_normalizada=""):
        if t.archivo:
            borrados += _borrar(t.archivo.path)
        borrados += _borrar(t.ruta_normalizada)
        t.archivo, t.ruta_normalizada = "", ""
        cambios = ["archivo", "ruta_normalizada"]
        if t.estado == "estimado":  # sin archivo ya no se puede imprimir
            t.estado = "descartado"
            cambios.append("estado")
        t.save(update_fields=cambios)
    Trabajo.objects.filter(creado__lt=limite, estado="estimado").update(estado="descartado")

    for hoja in PaginaEscaneada.objects.filter(escaneo__creado__lt=limite).exclude(imagen=""):
        borrados += _borrar(hoja.imagen.path)
        hoja.imagen = ""
        hoja.save(update_fields=["imagen"])
    Escaneo.objects.filter(creado__lt=limite, estado="borrador").update(estado="descartado")

    carpeta = Path(settings.CARPETA_ESCANEOS)
    if carpeta.is_dir():
        corte = limite.timestamp()
        for f in carpeta.rglob("*"):
            if f.is_file() and f.stat().st_mtime < corte:
                borrados += _borrar(f)
        _quitar_vacias(carpeta)
    # Fotos subidas para «Varias imágenes en hojas»: solo sirven mientras se arma el trabajo.
    hojas = Path(settings.MEDIA_ROOT) / "hojas"
    if hojas.is_dir():
        corte_hojas = (timezone.now() - timedelta(days=2)).timestamp()
        for lote in hojas.iterdir():
            if lote.is_dir() and lote.stat().st_mtime < corte_hojas:
                for f in lote.iterdir():
                    borrados += _borrar(f)
                try:
                    lote.rmdir()
                except OSError:
                    pass
    # Audios de clientes para currículums: el texto ya quedó guardado, el audio no hace falta.
    from curriculos import almacen

    corte_audios = (timezone.now() - timedelta(days=2)).isoformat()
    for codigo, _d in almacen.CURRICULOS.listar():
        for t in almacen.transcripciones(codigo):
            if t.archivo and t.creado < corte_audios:
                if (ruta := t.ruta(codigo)) and ruta.exists():
                    borrados += _borrar(ruta)
                almacen.actualizar_transcripcion(codigo, t.pk, archivo="")
    if borrados:
        log.info("Retención: %s archivos de más de %s días borrados", borrados, dias)
    return borrados

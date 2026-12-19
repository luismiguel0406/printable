"""Audios → texto en la misma PC (faster-whisper, sin internet), y datos que se reconocen solos."""

import logging
import re
import threading
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections

log = logging.getLogger(__name__)
EXTENSIONES = {".opus", ".ogg", ".oga", ".mp3", ".m4a", ".wav", ".aac", ".amr", ".webm", ".mp4", ".3gp", ".flac"}
MAX_MB = 25
_modelo_cache: dict = {}
_candado = threading.Lock()
_trabajando = threading.Event()


class ErrorTranscripcion(Exception):
    pass


# --- lo que se reconoce sin IA ------------------------------------------------
_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TEL = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?(8[024]9)\)?[\s.-]?(\d{3})[\s.-]?(\d{4})(?!\d)")
_RANGO = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*(?:-|–|—|al|a|hasta)\s*((?:19|20)\d{2}|la actualidad|hoy|actual)", re.I)
_ANIO = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")


def detectar(texto: str) -> dict:
    correos = list(dict.fromkeys(c.lower().rstrip(".") for c in _CORREO.findall(texto)))
    telefonos = list(dict.fromkeys("-".join(m) for m in _TEL.findall(texto)))
    fechas, usados = [], set()
    for a, b in _RANGO.findall(texto):
        fin = "actual" if not b[:1].isdigit() else b
        fechas.append(f"{a} – {fin}")
        usados.update({a, b})
    for a in _ANIO.findall(texto):
        if a not in usados and a not in fechas:
            fechas.append(a)
            usados.add(a)
    return {"correos": correos, "telefonos": telefonos, "fechas": list(dict.fromkeys(fechas))}


# --- reconocedor de voz -------------------------------------------------------
def _falso(ruta: Path) -> str:
    return f"Texto de prueba de {Path(ruta).name.split('_', 1)[-1] if '_' in Path(ruta).name else Path(ruta).name}"


def _whisper(ruta: Path) -> str:
    modelo = _modelo_cache.get("m")
    if modelo is None:
        carpeta = Path(settings.WHISPER_MODELO)
        if not (carpeta / "model.bin").exists():
            raise ErrorTranscripcion("Falta el reconocedor de voz. Vuelve a ejecutar el instalador de Printable.")
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise ErrorTranscripcion("Falta el reconocedor de voz. Vuelve a ejecutar el instalador de Printable.") from e
        modelo = _modelo_cache["m"] = WhisperModel(str(carpeta), device="cpu", compute_type="int8")
    try:
        partes, _info = modelo.transcribe(str(ruta), language="es", vad_filter=True, beam_size=1)
        return " ".join(p.text.strip() for p in partes).strip()
    except Exception as e:  # audio dañado o formato que no se puede leer
        raise ErrorTranscripcion(f"No se pudo escuchar este audio ({type(e).__name__}).") from e


def transcriptor():
    return _falso if getattr(settings, "TRANSCRIPTOR_BACKEND", "whisper") == "falso" else _whisper


# --- cola ---------------------------------------------------------------------
def procesar_pendientes() -> int:
    from . import almacen

    hechos = 0
    with _candado:
        while (pendientes := almacen.audios_pendientes()):
            codigo, t = pendientes[0]
            almacen.actualizar_transcripcion(codigo, t.pk, estado="procesando")
            try:
                ruta = t.ruta(codigo)
                if not ruta or not ruta.exists():
                    raise ErrorTranscripcion("El audio ya no está en la PC.")
                texto = transcriptor()(ruta)
                almacen.actualizar_transcripcion(codigo, t.pk, estado="listo", texto=texto or "(no se escuchó nada)", error="")
            except ErrorTranscripcion as e:
                almacen.actualizar_transcripcion(codigo, t.pk, estado="error", error=str(e)[:300])
            except Exception as e:
                log.exception("Error transcribiendo %s/%s", codigo, t.pk)
                almacen.actualizar_transcripcion(codigo, t.pk, estado="error", error=f"Error inesperado ({type(e).__name__}).")
            hechos += 1
    return hechos


def _hilo():
    try:
        procesar_pendientes()
    finally:
        close_old_connections()
        _trabajando.clear()


def encolar() -> None:
    """Empieza a transcribir lo pendiente (en segundo plano en la PC; directo en las pruebas)."""
    if not getattr(settings, "TRANSCRIBIR_EN_SEGUNDO_PLANO", True):
        procesar_pendientes()
        return
    if _trabajando.is_set():
        return
    _trabajando.set()
    threading.Thread(target=_hilo, name="transcribir", daemon=True).start()

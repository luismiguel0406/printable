"""Audios → texto con Gemini (en línea; lo hace el vigilante, que es quien puede leer la clave) y datos que se reconocen solos."""

import logging
import re
import threading
from pathlib import Path

from django.conf import settings

log = logging.getLogger(__name__)
EXTENSIONES = {".opus", ".ogg", ".oga", ".mp3", ".m4a", ".wav", ".aac", ".flac"}  # los que Gemini entiende
MAX_MB = 19
REINTENTAR_SEGUNDOS = 60
_candado = threading.Lock()


class ErrorTranscripcion(Exception):
    def __init__(self, mensaje: str, reintentable: bool = False):
        super().__init__(mensaje)
        self.reintentable = reintentable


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


def _gemini(ruta: Path) -> str:
    from cuadre import secreto
    from ia import gemini
    from ia.models import ConfigIA

    clave, modelo = secreto.leer("gemini"), ConfigIA.cargar().modelo
    if not clave or not modelo:
        raise ErrorTranscripcion("Falta configurar la IA (Gemini). El dueño la pone en Documentos → IA.", True)
    try:
        return gemini.transcribir(clave, modelo, Path(ruta).read_bytes(), gemini.tipo_de_audio(Path(ruta).name))
    except gemini.ErrorIA as e:
        raise ErrorTranscripcion(str(e), e.reintentable) from e


def transcriptor():
    return _falso if getattr(settings, "TRANSCRIPTOR_BACKEND", "gemini") == "falso" else _gemini


# --- cola ---------------------------------------------------------------------
def procesar_pendientes() -> int:
    """Transcribe lo pendiente. Lo que falla por internet, saldo o clave queda en espera y se reintenta al minuto."""
    from datetime import timedelta

    from django.utils import timezone

    from . import almacen

    hechos = 0
    ahora = timezone.now()
    with _candado:
        for codigo, t in almacen.audios_pendientes():
            if t.reintentar and t.reintentar > ahora.isoformat():
                continue
            almacen.actualizar_transcripcion(codigo, t.pk, estado="procesando")
            try:
                ruta = t.ruta(codigo)
                if not ruta or not ruta.exists():
                    raise ErrorTranscripcion("El audio ya no está en la PC.")
                texto = transcriptor()(ruta)
                almacen.actualizar_transcripcion(codigo, t.pk, estado="listo", texto=texto or "(no se escuchó nada)",
                                                 error="", reintentar="")
            except ErrorTranscripcion as e:
                if e.reintentable:
                    almacen.actualizar_transcripcion(codigo, t.pk, estado="pendiente", error=str(e)[:300],
                                                     reintentar=(ahora + timedelta(seconds=REINTENTAR_SEGUNDOS)).isoformat())
                else:
                    almacen.actualizar_transcripcion(codigo, t.pk, estado="error", error=str(e)[:300])
            except Exception as e:
                log.exception("Error transcribiendo %s/%s", codigo, t.pk)
                almacen.actualizar_transcripcion(codigo, t.pk, estado="error", error=f"Error inesperado ({type(e).__name__}).")
            hechos += 1
    return hechos


def encolar() -> None:
    """En la PC no hace nada: el vigilante revisa la cola cada pocos segundos (es quien puede leer la clave).
    En las pruebas transcribe enseguida."""
    if not getattr(settings, "TRANSCRIBIR_EN_SEGUNDO_PLANO", True):
        procesar_pendientes()

"""Leer el texto de hojas que son una imagen (CV escaneado, foto pegada en el Word).

Usa el lector de texto que trae Windows (Windows.Media.Ocr): sin internet, sin clave y sin mandar nada fuera de la PC.
En las pruebas se usa uno falso.
"""
import hashlib
import logging
import threading
from pathlib import Path

from django.conf import settings

log = logging.getLogger(__name__)
MIN_TEXTO = 40          # una hoja con menos letras que esto se trata como imagen
MAX_PAGINAS = 30        # hojas que se revisan por documento
MAX_LEIDAS = 15         # hojas-imagen que se leen por documento (el lector tarda ~1 s por hoja)
DPI = 200
FALSO: dict[str, str] = {}
_motor = None
_candado = threading.Lock()
_hilos = threading.local()
_leidas: dict[tuple, str] = {}     # (archivo, fecha, tamaño, lector, hoja) → texto: Imprimir pregunta varias veces
MAX_CACHE = 300


class ErrorOCR(Exception):
    pass


def huella_imagen(datos: bytes) -> str:
    """Huella de los píxeles de una imagen (para el lector falso de las pruebas)."""
    import io

    from PIL import Image

    with Image.open(io.BytesIO(datos)) as img:
        return hashlib.sha256(img.convert("RGB").tobytes()).hexdigest()


def _falso(pagina) -> str:
    import fitz

    textos = []
    for xref, *_ in pagina.get_images(full=True):
        pix = fitz.Pixmap(pagina.parent, xref)
        if pix.n - pix.alpha != 3:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        if pix.alpha:
            pix = fitz.Pixmap(pix, 0)
        textos.append(FALSO.get(hashlib.sha256(pix.samples).hexdigest(), ""))
    return "\n".join(t for t in textos if t)


def _iniciar_hilo() -> None:
    """WinRT pide iniciarse en cada hilo que lo usa (Printable atiende cada pedido en un hilo)."""
    if getattr(_hilos, "listo", False):
        return
    from winrt.runtime import ApartmentType, init_apartment
    try:
        init_apartment(ApartmentType.MULTI_THREADED)
    except Exception:
        pass  # ya estaba iniciado en este hilo
    _hilos.listo = True


def _motor_windows():
    global _motor
    try:
        _iniciar_hilo()
    except Exception as e:
        raise ErrorOCR(f"El lector de texto de Windows no está disponible ({type(e).__name__}).") from e
    if _motor is not None:
        return _motor
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
    except Exception as e:
        raise ErrorOCR(f"El lector de texto de Windows no está disponible ({type(e).__name__}).") from e
    motor = None
    for etiqueta in ("es-MX", "es-ES", "es-US", "es"):
        try:
            idioma = Language(etiqueta)
            if OcrEngine.is_language_supported(idioma):
                motor = OcrEngine.try_create_from_language(idioma)
                break
        except Exception:
            continue
    if motor is None:
        motor = OcrEngine.try_create_from_user_profile_languages()
    if motor is None:
        idiomas = list(OcrEngine.available_recognizer_languages)
        motor = OcrEngine.try_create_from_language(idiomas[0]) if idiomas else None
    if motor is None:
        raise ErrorOCR("Windows no tiene ningún idioma para leer texto en imágenes.")
    _motor = motor
    return motor


def _windows(pagina) -> str:
    import asyncio

    import fitz
    from PIL import Image

    with _candado:
        motor = _motor_windows()
        from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine

        try:
            maximo = int(OcrEngine.max_image_dimension)
        except Exception:
            maximo = 2600
        lado = max(pagina.rect.width, pagina.rect.height) or 1
        zoom = min(DPI / 72, maximo / lado)
        pix = pagina.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csRGB, alpha=False)
        bgra = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA").tobytes("raw", "BGRA")
        mapa = SoftwareBitmap.create_copy_from_buffer(bgra, BitmapPixelFormat.BGRA8, pix.width, pix.height,
                                                      BitmapAlphaMode.PREMULTIPLIED)

        async def reconocer():
            return await motor.recognize_async(mapa)
        resultado = asyncio.run(reconocer())
        return "\n".join(linea.text for linea in resultado.lines)


def leer_pagina(pagina) -> str:
    """El texto de una hoja leyendo su imagen. '' si no se pudo."""
    lector = _falso if getattr(settings, "OCR_BACKEND", "windows") == "falso" else _windows
    try:
        return lector(pagina).strip()
    except ErrorOCR as e:
        log.warning("%s", e)
    except Exception:
        log.warning("No se pudo leer la imagen de una hoja", exc_info=True)
    return ""


def _leer_con_cache(ruta: Path, pagina, i: int) -> str:
    try:
        st = Path(ruta).stat()
        clave = (str(ruta), st.st_mtime_ns, st.st_size, getattr(settings, "OCR_BACKEND", "windows"), i)
    except OSError:
        return leer_pagina(pagina)
    if clave not in _leidas:
        if len(_leidas) >= MAX_CACHE:
            _leidas.clear()
        _leidas[clave] = leer_pagina(pagina)
    return _leidas[clave]


def texto_por_pagina(ruta: Path, max_leidas: int = MAX_LEIDAS) -> list[str]:
    """El texto de cada hoja; las que son imagen se leen con el lector de Windows."""
    import fitz

    paginas, leidas = [], 0
    try:
        with fitz.open(ruta) as doc:
            for i in range(min(doc.page_count, MAX_PAGINAS)):
                pagina = doc[i]
                texto = pagina.get_text()
                if len(texto.strip()) < MIN_TEXTO and leidas < max_leidas and pagina.get_images():
                    leidas += 1
                    texto = _leer_con_cache(ruta, pagina, i) or texto
                paginas.append(texto)
    except Exception:
        log.info("No se pudo abrir %s", ruta, exc_info=True)
    return paginas

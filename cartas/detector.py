"""¿Este documento es una carta de las que hace el negocio? Para cobrar también las hechas fuera de Printable."""

import re
from pathlib import Path

from curriculos import detector as cv

TITULOS = re.compile(r"\b(carta de (trabajo|recomendacion|no objecion|renuncia|referencia laboral)|solicitud de vacaciones"
                     r"|otorgo (un )?poder|poder (amplio|especial|simple))\b")
FRASES = [r"\ba quien pueda interesar\b", r"\bhacemos constar\b", r"\b(cedula|portador[a]?)\b"]
MAX_PAGINAS = 2


def es_carta(ruta: Path) -> bool:
    import fitz

    try:
        with fitz.open(ruta) as doc:
            if doc.page_count > MAX_PAGINAS:
                return False
    except Exception:
        return False
    return es_texto_carta(cv.texto(ruta))


def es_texto_carta(texto: str) -> bool:
    plano = cv.plano(texto)
    if TITULOS.search(plano) or re.search(r"^\s*poder\b", plano):
        return True
    return sum(1 for f in FRASES if re.search(f, plano)) >= 2

"""¿Este documento es un currículum? Para que los hechos fuera de la pantalla Currículums no se escapen sin cobrar."""

import re
import unicodedata
from pathlib import Path

import fitz

MARCA = "printable-cv:"
MAX_PAGINAS = 3
EXPLICITO = re.compile(r"\b(curriculum|curriculo|hoja de vida|resume)\b")
SECCIONES = [
    r"\bexperiencia\b", r"\b(educacion|formacion|estudios|escolaridad)\b", r"\breferencias\b",
    r"\b(habilidades|aptitudes|competencias|destrezas)\b", r"\b(perfil|objetivo|sobre mi|acerca de mi)\b",
    r"\bidiomas\b", r"\bdatos personales\b",
]


def _plano(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


def revisar(ruta: Path) -> str:
    """'printable' si lo hizo Printable, 'cv' si parece un currículum, '' si no."""
    try:
        with fitz.open(ruta) as doc:
            if MARCA in (doc.metadata or {}).get("keywords", ""):
                return "printable"
            texto = " ".join(doc[i].get_text() for i in range(min(doc.page_count, MAX_PAGINAS + 1)))
            paginas = doc.page_count
    except Exception:
        return ""
    if MARCA in texto:
        return "printable"
    if paginas > MAX_PAGINAS:
        return ""
    plano = _plano(texto)
    if EXPLICITO.search(plano):
        return "cv"
    return "cv" if sum(1 for s in SECCIONES if re.search(s, plano)) >= 3 else ""

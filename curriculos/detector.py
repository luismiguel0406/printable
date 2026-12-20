"""¿Este documento es un currículum? Para que los hechos fuera de la pantalla Currículums no se escapen sin cobrar."""

import re
import unicodedata
from pathlib import Path

import fitz

from .sello import valida

MAX_PAGINAS = 3
EXPLICITO = re.compile(r"\b(curriculum|curriculo|hoja de vida|resume)\b")
SECCIONES = [
    r"\bexperiencia\b", r"\b(educacion|formacion|estudios|escolaridad)\b", r"\b(referencias|refrencias|referencia)\b",
    r"\b(habilidades|aptitudes|competencias|destrezas)\b", r"\b(perfil|objetivo|sobre mi|acerca de mi)\b",
    r"\bidiomas\b", r"\bdatos personales\b",
]


def _plano(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    # títulos escritos con letras separadas: «e d u c a c i o n» → «educacion»
    return re.sub(r"\b(?:\w ){3,}\w\b", lambda m: m.group(0).replace(" ", ""), texto)


def texto(ruta: Path) -> str:
    try:
        with fitz.open(ruta) as doc:
            return "\n".join(doc[i].get_text() for i in range(min(doc.page_count, MAX_PAGINAS + 1)))
    except Exception:
        return ""


def plano(texto_: str) -> str:
    return " ".join(_plano(texto_).split())


def _secciones(plano_: str) -> int:
    return sum(1 for s in SECCIONES if re.search(s, plano_))


def es_texto_cv(texto_: str) -> bool:
    plano_ = _plano(texto_)
    return bool(EXPLICITO.search(plano_)) or _secciones(plano_) >= 3


def buscar_cv(paginas: list[str]) -> int | None:
    """La hoja donde empieza la hoja de vida, aunque delante haya certificados, la cédula u otros anexos."""
    for i, t in enumerate(paginas):
        if es_texto_cv(t):
            return i
    for i in range(len(paginas) - 1):   # una hoja de vida repartida en dos hojas
        if _secciones(_plano(paginas[i])) >= 1 and es_texto_cv(paginas[i] + "\n" + paginas[i + 1]):
            return i
    return None


def revisar(ruta: Path) -> str:
    """'printable' si lo hizo Printable, 'cv' si parece un currículum, '' si no."""
    try:
        with fitz.open(ruta) as doc:
            if valida((doc.metadata or {}).get("keywords", "")):
                return "printable"
            texto = " ".join(doc[i].get_text() for i in range(min(doc.page_count, MAX_PAGINAS + 1)))
            paginas = doc.page_count
    except Exception:
        return ""
    if valida(texto):
        return "printable"
    if paginas > MAX_PAGINAS:
        return ""
    plano = _plano(texto)
    if EXPLICITO.search(plano):
        return "cv"
    return "cv" if sum(1 for s in SECCIONES if re.search(s, plano)) >= 3 else ""

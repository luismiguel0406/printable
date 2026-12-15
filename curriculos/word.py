"""Plantillas propias en Word: revisar sus marcas, llenarlas y pasarlas a PDF o imagen."""

import base64
import importlib.util
import sys
import tempfile
from pathlib import Path

import fitz

PERMITIDAS = {"nombre", "puesto", "telefono", "correo", "direccion", "nacimiento", "perfil",
              "experiencia", "estudios", "habilidades", "idiomas", "referencias", "foto"}


class ErrorPlantilla(Exception):
    pass


def hay_word() -> bool:
    return sys.platform == "win32" and importlib.util.find_spec("win32com") is not None


def _abrir(ruta: Path):
    from docxtpl import DocxTemplate

    try:
        return DocxTemplate(str(ruta))
    except Exception as e:  # no es un .docx (zip) válido
        raise ErrorPlantilla("El archivo no es un documento de Word (.docx) válido.") from e


def validar(ruta: Path) -> list[str]:
    """Marcas desconocidas (lista vacía = todo bien). Lanza ErrorPlantilla si la plantilla no se puede leer."""
    tpl = _abrir(ruta)
    try:
        usadas = tpl.get_undeclared_template_variables()
    except ErrorPlantilla:
        raise
    except Exception as e:
        raise ErrorPlantilla(f"Hay una marca mal cerrada o escrita en la plantilla ({str(e)[:120]}).") from e
    return sorted(set(usadas) - PERMITIDAS)


def llenar(ruta: Path, datos: dict, foto: Path | None, destino: Path) -> Path:
    from docx.shared import Mm
    from docxtpl import InlineImage

    tpl = _abrir(ruta)
    contexto = {**datos, "foto": InlineImage(tpl, str(foto), width=Mm(32)) if foto else ""}
    try:
        tpl.render(contexto, autoescape=True)
    except Exception as e:
        raise ErrorPlantilla(f"No se pudo llenar la plantilla ({str(e)[:120]}).") from e
    destino.parent.mkdir(parents=True, exist_ok=True)
    tpl.save(str(destino))
    return destino


def a_pdf(docx: Path, carpeta: Path) -> Path:
    from trabajos.conversion import ArchivoNoValido, convertir_word_a_pdf

    try:
        return convertir_word_a_pdf(docx, carpeta)
    except ArchivoNoValido as e:
        raise ErrorPlantilla(str(e)) from e


def vista_png(ruta: Path, datos: dict, foto: Path | None) -> str:
    """HTML con la primera hoja como imagen, para la vista previa del editor."""
    with tempfile.TemporaryDirectory() as tmp:
        lleno = llenar(ruta, datos, foto, Path(tmp) / "vista.docx")
        pdf = a_pdf(lleno, Path(tmp))
        with fitz.open(pdf) as doc:
            hojas = doc.page_count
            png = doc[0].get_pixmap(dpi=110).tobytes("png")
    aviso = f'<div style="position:absolute;top:8px;right:8px;background:#b3261e;color:#fff;font:600 14px sans-serif;padding:4px 10px;border-radius:6px">{hojas} hojas</div>' if hojas > 1 else ""
    return ('<!DOCTYPE html><html><body style="margin:0;background:#fff">' + aviso +
            f'<img src="data:image/png;base64,{base64.b64encode(png).decode()}" style="width:816px;display:block" alt="Vista previa"></body></html>')

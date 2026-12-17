"""Las plantillas de fábrica: HTML de una hoja carta, igual en la vista previa y en el PDF."""

from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.templatetags.static import static

from .datos import iniciales

PLANTILLAS = {"clasica": "Clásica", "moderna": "Moderna", "destacada": "Destacada"}
FUENTES = Path(settings.BASE_DIR) / "static" / "fonts" / "cv"


def render(datos: dict, plantilla: str, foto_url: str = "", para_pdf: bool = False) -> str:
    plantilla = plantilla if plantilla in PLANTILLAS else "clasica"
    base_fuentes = FUENTES.as_uri() if para_pdf else static("fonts/cv")
    return render_to_string(f"curriculos/hoja_{plantilla}.html", {
        "d": datos, "foto": foto_url, "iniciales": iniciales(datos.get("nombre", "")) or "CV",
        "fuentes": base_fuentes, "para_pdf": para_pdf,
    })

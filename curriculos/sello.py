"""Marca invisible y opaca en los PDF de currículum que hace Printable (no dice qué es ni quién la puso)."""

import hashlib
import hmac
import re
from pathlib import Path

import fitz
from django.conf import settings

PATRON = re.compile(r"ref-([0-9A-Z]{1,12})-([0-9a-f]{16})")


def ficha(pk, espacio: str = "cv") -> str:
    firma = hmac.new(settings.SECRET_KEY.encode(), f"{espacio}:{pk}".encode(), hashlib.sha256).hexdigest()[:16]
    return f"ref-{pk}-{firma}"


def leer(texto: str, espacio: str = "cv") -> str | None:
    """El número (de currículum, o de carta con espacio="carta") de la primera referencia auténtica del texto."""
    for m in PATRON.finditer(texto or ""):
        if hmac.compare_digest(ficha(m.group(1), espacio), m.group(0)):
            return m.group(1)
    return None


def valida(texto: str) -> bool:
    return leer(texto) is not None


def leer_archivo(ruta: Path, espacio: str = "cv") -> str | None:
    """Referencia guardada en un PDF (palabras clave o texto) o en un Word (palabras clave del archivo)."""
    ruta = Path(ruta)
    try:
        if ruta.suffix.lower() in (".docx", ".docm", ".dotx"):
            import zipfile

            with zipfile.ZipFile(ruta) as z:
                return leer(z.read("docProps/core.xml").decode("utf-8", "replace"), espacio)
        with fitz.open(ruta) as doc:
            return (leer((doc.metadata or {}).get("keywords", ""), espacio)
                    or leer(" ".join(p.get_text() for p in doc), espacio))
    except Exception:
        return None


def sellar(ruta: Path, pk, espacio: str = "cv") -> None:
    ruta = Path(ruta)
    marca = ficha(pk, espacio)
    with fitz.open(ruta) as doc:
        meta = dict(doc.metadata or {})
        meta["keywords"] = marca
        doc.set_metadata(meta)
        pagina = doc[0]
        # texto invisible (render_mode=3): no se ve ni se imprime, pero queda en el documento
        pagina.insert_text((2, pagina.rect.height - 2), marca, fontsize=1, render_mode=3)
        doc.save(ruta, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)

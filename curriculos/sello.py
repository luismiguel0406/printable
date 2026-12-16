"""Marca invisible y opaca en los PDF de currículum que hace Printable (no dice qué es ni quién la puso)."""

import hashlib
import hmac
import re
from pathlib import Path

import fitz
from django.conf import settings

PATRON = re.compile(r"ref-(\d+)-([0-9a-f]{16})")


def ficha(pk: int) -> str:
    firma = hmac.new(settings.SECRET_KEY.encode(), f"cv:{pk}".encode(), hashlib.sha256).hexdigest()[:16]
    return f"ref-{pk}-{firma}"


def valida(texto: str) -> bool:
    return any(hmac.compare_digest(ficha(int(m.group(1))), m.group(0)) for m in PATRON.finditer(texto or ""))


def sellar(ruta: Path, pk: int) -> None:
    ruta = Path(ruta)
    marca = ficha(pk)
    with fitz.open(ruta) as doc:
        meta = dict(doc.metadata or {})
        meta["keywords"] = marca
        doc.set_metadata(meta)
        pagina = doc[0]
        # texto invisible (render_mode=3): no se ve ni se imprime, pero queda en el documento
        pagina.insert_text((2, pagina.rect.height - 2), marca, fontsize=1, render_mode=3)
        doc.save(ruta, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)

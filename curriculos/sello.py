"""Marca invisible en los PDF de currículum que hace Printable (en los datos del PDF y como texto invisible)."""

from pathlib import Path

import fitz

from .detector import MARCA


def sellar(ruta: Path, pk: int) -> None:
    ruta = Path(ruta)
    with fitz.open(ruta) as doc:
        meta = dict(doc.metadata or {})
        meta["keywords"] = f"{MARCA}{pk}"
        meta["producer"] = "Printable"
        doc.set_metadata(meta)
        pagina = doc[0]
        # texto invisible (render_mode=3) en la esquina: no se ve ni se imprime, pero queda en el documento
        pagina.insert_text((2, pagina.rect.height - 2), f"{MARCA}{pk}", fontsize=1, render_mode=3)
        doc.save(ruta, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)

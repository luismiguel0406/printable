"""Quién creó o modificó un archivo, según el propio archivo (Word o PDF)."""

import re
import zipfile
from pathlib import Path

import fitz

IMPRESORAS_VIRTUALES = ("clawpdf", "pdfcreator", "ghostscript", "microsoft: print to pdf", "printable")


def autores(ruta: Path) -> list[str]:
    ruta = Path(ruta)
    try:
        if ruta.suffix.lower() in (".docx", ".docm", ".dotx"):
            with zipfile.ZipFile(ruta) as z:
                xml = z.read("docProps/core.xml").decode("utf-8", "replace")
            nombres = [re.search(rf"<{t}>(.*?)</{t}>", xml, re.S) for t in ("dc:creator", "cp:lastModifiedBy")]
            return [m.group(1).strip() for m in nombres if m and m.group(1).strip()]
        if ruta.suffix.lower() == ".pdf":
            with fitz.open(ruta) as doc:
                meta = doc.metadata or {}
            if any(v in (meta.get("producer", "") + meta.get("creator", "")).lower() for v in IMPRESORAS_VIRTUALES):
                return []  # Ctrl+P: el «autor» es solo el usuario de Windows que imprimió
            return [meta["author"].strip()] if (meta.get("author") or "").strip() else []
    except Exception:
        return []
    return []

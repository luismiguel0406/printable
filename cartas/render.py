"""Dibuja los bloques de una carta: HTML (vista previa y PDF) y Word, con el estilo de las cartas del negocio."""

import re
from pathlib import Path

from django.utils.html import escape

from .tipos import Bloque

NEGRITA = re.compile(r"\*\*(.*?)\*\*")
ALINEAR_CSS = {"izq": "left", "centro": "center", "der": "right", "just": "justify"}


def _trozos(texto: str) -> list[tuple[str, bool]]:
    partes = NEGRITA.split(texto)
    return [(p, i % 2 == 1) for i, p in enumerate(partes) if p]


def html(bloques: list[Bloque], para_pdf: bool = False) -> str:
    filas = []
    for b in bloques:
        if b.imagen:
            src = Path(b.imagen).as_uri() if para_pdf else b.imagen
            filas.append(f'<p style="text-align:center;margin:0 0 {b.despues}pt;line-height:0">'
                         f'<img src="{escape(src)}" alt="" style="max-height:1in;max-width:3.2in"></p>')
            continue
        contenido = "".join(f"<b>{escape(t)}</b>" if n else escape(t) for t, n in _trozos(b.texto)) or "&nbsp;"
        estilo = f"text-align:{ALINEAR_CSS[b.alinear]};font-size:{b.tam}pt;margin:0 0 {b.despues}pt"
        if b.negrita:
            estilo += ";font-weight:700"
        filas.append(f'<p style="{estilo}">{contenido}</p>')
    fondo = "" if para_pdf else "box-shadow:0 0 0 1px #ddd;"
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
            "@page{size:8.5in 11in;margin:0}html,body{margin:0;background:#fff}"
            f".hoja{{width:8.5in;min-height:11in;box-sizing:border-box;padding:1in;{fondo}"
            "font-family:Arial,'Liberation Sans',Helvetica,sans-serif;font-size:12pt;line-height:1.5;color:#000}"
            "p{white-space:pre-wrap}</style></head><body><div class='hoja'>" + "".join(filas) + "</div></body></html>")


def word(bloques: list[Bloque], destino: Path, ref: str = "") -> Path:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt

    alinear = {"izq": WD_ALIGN_PARAGRAPH.LEFT, "centro": WD_ALIGN_PARAGRAPH.CENTER,
               "der": WD_ALIGN_PARAGRAPH.RIGHT, "just": WD_ALIGN_PARAGRAPH.JUSTIFY}
    d = docx.Document()
    s = d.sections[0]
    s.page_width, s.page_height = Inches(8.5), Inches(11)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Inches(1)
    normal = d.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(12)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    for b in bloques:
        p = d.add_paragraph()
        p.alignment = alinear[b.alinear]
        if b.imagen:
            from PIL import Image

            with Image.open(b.imagen) as im:
                ancho, alto = im.size
            alto_in = 1.0  # igual que en el PDF: hasta 1" de alto y 3.2" de ancho
            if alto_in * ancho / alto > 3.2:
                alto_in = 3.2 * alto / ancho
            p.add_run().add_picture(str(b.imagen), height=Inches(alto_in))
            p.paragraph_format.space_after = Pt(b.despues)
            continue
        p.paragraph_format.space_after = Pt(b.despues)
        # como la carta de ejemplo: líneas de 18 pt (lo que se ve en el PDF)
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
        p.paragraph_format.line_spacing = Pt(18)
        for texto, negrita in _trozos(b.texto):
            r = p.add_run(texto)
            r.bold = negrita or b.negrita
            r.font.name, r.font.size = "Arial", Pt(b.tam)
    d.core_properties.keywords = ref
    d.core_properties.author = ""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    d.save(destino)
    return destino

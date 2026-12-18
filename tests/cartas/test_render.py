import docx
from docx.shared import Pt

from cartas import render, tipos

from .test_tipos import RAFAEL


def _bloques(**cambios):
    return tipos.bloques("trabajo", tipos.limpiar("trabajo", {**RAFAEL, **cambios}))


def test_html_con_negritas_y_tamano_carta():
    html = render.html(_bloques())
    assert "<b>Rafael Rey Lantigua Jorge</b>" in html and "8.5in 11in" in html and "Arial" in html
    assert "**" not in html


def test_html_escapa_lo_escrito():
    html = render.html(_bloques(empresa="<script>alert(1)</script>"))
    assert "<script>alert" not in html and "&lt;script&gt;" in html


def test_word_igual_al_estilo_de_luis(tmp_path):
    ruta = render.word(_bloques(), tmp_path / "c.docx", ref="ref-1-abc")
    d = docx.Document(ruta)
    s = d.sections[0]
    assert round(s.page_width.inches, 1) == 8.5 and round(s.page_height.inches, 1) == 11.0
    assert round(s.left_margin.inches, 2) == 1.0 and round(s.top_margin.inches, 2) == 1.0
    p = d.paragraphs[5]
    assert p.text.startswith("Por medio de la presente")
    negritas = [r.text for r in p.runs if r.bold]
    assert "Rafael Rey Lantigua Jorge" in negritas and "RD$50,000.00" in negritas
    assert all(r.font.name == "Arial" and r.font.size == Pt(12) for r in p.runs)
    assert d.core_properties.keywords == "ref-1-abc"

"""CVs con certificados anexados delante y CVs que son una imagen (escaneados o foto pegada en el Word)."""
import io
import os
from decimal import Decimal

import fitz
import pytest
from PIL import Image, ImageDraw

from cartas import almacen as almacen_cartas
from curriculos import almacen
from curriculos.models import ConfigCurriculos, HuellaDocumento
from documentos import importar, ocr

from .test_importar import CARTA, CV_ANA, pdf

pytestmark = pytest.mark.django_db

CERTIFICADO = ["INFOTEP", "Certificado", "Se otorga el presente a Ana Pérez", "por haber completado el curso de",
               "Atención al Cliente", "Santo Domingo, 12 de marzo de 2022"]


def varias(ruta, paginas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for lineas in paginas:
        pg = doc.new_page(width=612, height=792)
        for i, l in enumerate(lineas):
            pg.insert_text((72, 72 + 18 * i), l, fontsize=10)
    doc.save(ruta)
    return ruta


def imagen(ruta, lineas, paginas_antes=()):
    """Un PDF cuyas hojas son fotos: sin texto que leer."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for lineas_hoja in [*paginas_antes, lineas]:
        img = Image.new("RGB", (1275, 1650), "white")
        d = ImageDraw.Draw(img)
        for i, l in enumerate(lineas_hoja):
            d.text((150, 150 + 40 * i), l, fill="black")
        b = io.BytesIO(); img.save(b, "PNG")
        doc.new_page(width=612, height=792).insert_image(fitz.Rect(0, 0, 612, 792), stream=b.getvalue())
        # para el lector falso: lo que «se ve» en la foto
        ocr.FALSO[ocr.huella_imagen(b.getvalue())] = "\n".join(lineas_hoja)
    doc.save(ruta)
    return ruta


@pytest.fixture(autouse=True)
def base(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.OCR_BACKEND = "falso"
    ocr.FALSO.clear()
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": Decimal("300"), "precio_actualizar": Decimal("150")})


def test_cv_con_certificados_delante(tmp_path):
    vieja = tmp_path / "viejos"
    varias(vieja / "ana con anexos.pdf", [CERTIFICADO, CERTIFICADO, ["Cédula de identidad"], CV_ANA, CERTIFICADO])
    r = importar.importar(vieja)
    assert (r["curriculos"], r["saltados"]) == (1, [])
    [cv] = almacen.todos()
    assert cv.cliente == "Ana Pérez" and cv.telefono == "809-555-0101"   # el nombre de la hoja de vida, no del certificado
    [t] = almacen.transcripciones(cv.pk)
    assert t.texto.startswith("Ana Pérez")


def test_documento_largo_que_no_es_cv_se_salta(tmp_path):
    vieja = tmp_path / "viejos"
    varias(vieja / "catalogo.pdf", [["Catálogo de productos", f"Artículo {i}", "Precio RD$ 100"] for i in range(8)])
    assert importar.importar(vieja)["saltados"] == ["catalogo.pdf"]


def test_cv_que_es_una_imagen(tmp_path):
    vieja = tmp_path / "viejos"
    imagen(vieja / "cv escaneado.pdf", CV_ANA)
    r = importar.importar(vieja)
    assert r["curriculos"] == 1
    [cv] = almacen.todos()
    assert cv.cliente == "Ana Pérez" and cv.datos["correo"] == "ana@correo.com"
    [t] = almacen.transcripciones(cv.pk)
    assert "Farmacia Carol" in t.texto            # lo leído queda para «Llenar con IA»


def test_cv_imagen_con_certificados_escaneados_delante(tmp_path):
    vieja = tmp_path / "viejos"
    imagen(vieja / "todo escaneado.pdf", CV_ANA, paginas_antes=[CERTIFICADO, CERTIFICADO])
    assert importar.importar(vieja)["curriculos"] == 1


def test_carta_que_es_una_imagen(tmp_path):
    vieja = tmp_path / "viejos"
    imagen(vieja / "carta escaneada.pdf", CARTA)
    assert importar.importar(vieja)["cartas"] == 1
    assert almacen_cartas.todas()[0].persona == "Rafael Lantigua"


def test_sin_texto_no_registra_huella_vacia(tmp_path):
    vieja = tmp_path / "viejos"
    imagen(vieja / "cv escaneado.pdf", CV_ANA)
    importar.importar(vieja)
    from curriculos.identificar import huella_texto
    assert not HuellaDocumento.objects.filter(huella=huella_texto("")).exists()


def test_imagen_que_no_se_puede_leer_se_salta(tmp_path, settings):
    vieja = tmp_path / "viejos"
    imagen(vieja / "foto.pdf", ["algo"])
    ocr.FALSO.clear()                              # el lector no saca nada
    assert importar.importar(vieja)["saltados"] == ["foto.pdf"]


@pytest.mark.skipif(os.name != "nt", reason="el lector de texto de Windows solo existe en Windows")
def test_lector_de_windows_de_verdad(tmp_path, settings):
    settings.OCR_BACKEND = "windows"
    try:
        ocr._motor_windows()
    except ocr.ErrorOCR as e:
        pytest.skip(f"Este Windows no tiene el lector: {e}")
    from PIL import ImageFont
    img = Image.new("RGB", (1700, 600), "white")
    d = ImageDraw.Draw(img)
    try:
        fuente = ImageFont.truetype("arial.ttf", 64)
    except OSError:
        fuente = ImageFont.load_default(size=64)
    d.text((80, 80), "CURRICULUM VITAE", fill="black", font=fuente)
    d.text((80, 250), "Experiencia laboral", fill="black", font=fuente)
    b = io.BytesIO(); img.save(b, "PNG")
    doc = fitz.open(); doc.new_page(width=612, height=216).insert_image(fitz.Rect(0, 0, 612, 216), stream=b.getvalue())
    doc.save(tmp_path / "x.pdf")
    with fitz.open(tmp_path / "x.pdf") as d2:
        texto = ocr.leer_pagina(d2[0]).lower()
    assert "curriculum" in texto and "experiencia" in texto

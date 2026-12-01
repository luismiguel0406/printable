import pytest
from PIL import Image

from trabajos.conversion import Documento
from trabajos.servicios import estimar


@pytest.fixture
def doc_foto(tmp_path):
    def crear(color):
        ruta = tmp_path / f"{color}.png"
        Image.new("RGB", (600, 400), color).save(ruta)
        return Documento(ruta, "imagen", 1)

    return crear


def test_estimar_suma_por_copias(perfil_glossy_4x6, doc_foto):
    e = estimar(doc_foto("black"), perfil_glossy_4x6, [1], 3, "ajustar")
    assert e.copias == 3
    assert e.total == e.detalles[0].precio.precio * 3
    assert e.detalles[0].numero == 1
    assert e.detalles[0].miniatura.height == 300


def test_estimar_perfil_bn_no_usa_color(perfil_bn_carta, doc_foto):
    c = estimar(doc_foto((0, 255, 255)), perfil_bn_carta, [1], 1, "ajustar").detalles[0].cobertura
    assert c.c == c.m == c.y == 0 and c.k > 0


def test_estimar_mas_tinta_cuesta_mas(perfil_glossy_4x6, doc_foto, db):
    from tarifas.models import Configuracion

    conf = Configuracion.obtener()
    conf.redondeo = 0
    conf.save()
    blanco = estimar(doc_foto("white"), perfil_glossy_4x6, [1], 1, "ajustar").total
    negro = estimar(doc_foto("black"), perfil_glossy_4x6, [1], 1, "ajustar").total
    assert negro > blanco


def test_porcentaje_con_tinta():
    from trabajos.cobertura import porcentaje_con_tinta

    img = Image.new("RGB", (100, 100), "white")
    assert porcentaje_con_tinta(img) == 0
    img.paste((30, 30, 30), (0, 0, 100, 50))
    assert porcentaje_con_tinta(img) == 50
    img.paste((250, 250, 250), (0, 50, 100, 100))  # casi blanco: no cuenta
    assert porcentaje_con_tinta(img) == 50
    assert porcentaje_con_tinta(Image.new("RGB", (10, 10), (200, 230, 255))) == 100  # celeste claro sí cuenta


def test_pagina_en_blanco_cobra_primer_tramo_negro(perfil, doc_foto):
    from decimal import Decimal

    d = estimar(doc_foto("white"), perfil, [1], 2, "ajustar")
    det = d.detalles[0]
    assert (det.tramo, det.con_color, det.porcentaje) == ("Texto B/N", False, 0)
    assert det.precio.precio == Decimal("20") and d.total == Decimal("40")


def test_pagina_de_color_usa_tabla_color(perfil, doc_foto):
    det = estimar(doc_foto((0, 160, 255)), perfil, [1], 1, "ajustar").detalles[0]
    assert det.con_color and det.porcentaje > 0
    assert det.precio.precio == perfil.tramos.get(tipo="color", nombre=det.tramo).precio and det.tramo in {"Varias imágenes", "Medio color", "Semi completo", "Completo"}


def test_perfil_bn_cobra_con_tabla_negro(perfil_bn_carta, doc_foto):
    det = estimar(doc_foto((0, 160, 255)), perfil_bn_carta, [1], 1, "ajustar").detalles[0]
    assert det.tramo in {"Texto B/N", "Texto/Foto", "Foto grande B/N", "Pleno B/N"}


def test_mas_tinta_tramo_mas_caro(perfil_glossy_4x6, doc_foto, tmp_path):
    from trabajos.conversion import Documento

    ruta = tmp_path / "poco.png"
    img = Image.new("RGB", (600, 400), "white")
    img.paste((0, 160, 255), (0, 0, 60, 40))
    img.save(ruta)
    poco = estimar(Documento(ruta, "imagen", 1), perfil_glossy_4x6, [1], 1, "ajustar").total
    lleno = estimar(doc_foto((0, 160, 255)), perfil_glossy_4x6, [1], 1, "ajustar").total
    assert lleno > poco


def test_miniatura_en_gris_con_perfil_bn(perfil_bn_carta, doc_foto):
    """Con un perfil de escala de grises la vista previa se ve como saldrá: sin color."""
    mini = estimar(doc_foto((255, 0, 0)), perfil_bn_carta, [1], 1, "ajustar").detalles[0].miniatura
    r, g, b = mini.convert("RGB").getpixel((mini.width // 2, mini.height // 2))
    assert r == g == b


def test_miniatura_a_color_con_perfil_color(perfil_glossy_4x6, doc_foto):
    mini = estimar(doc_foto((255, 0, 0)), perfil_glossy_4x6, [1], 1, "ajustar").detalles[0].miniatura
    r, g, b = mini.convert("RGB").getpixel((mini.width // 2, mini.height // 2))
    assert r > 200 and g < 50

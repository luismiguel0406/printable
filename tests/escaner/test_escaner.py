from decimal import Decimal

import pymupdf
import pytest
from PIL import Image

from escaner import obtener_controlador
from escaner import servicios
from escaner.models import Escaneo
from papeleria.models import Articulo, Venta

pytestmark = pytest.mark.django_db


@pytest.fixture
def escaneo(admin_user):
    return Escaneo.objects.create(usuario=admin_user, color=True, dpi=200)


@pytest.fixture
def datos(settings, tmp_path):
    settings.CARPETA_ESCANEOS = tmp_path / "escaneos"
    settings.MEDIA_ROOT = tmp_path / "media"
    return tmp_path


def test_controlador_falso_lista_y_escanea():
    c = obtener_controlador()
    [d] = c.listar()
    img = c.escanear(d.id, color=False, dpi=200)
    assert isinstance(img, Image.Image) and img.mode == "L"
    assert img.width == round(8.5 * 200)


def test_cobrar_tres_paginas_hace_un_pdf_y_una_venta(escaneo, datos):
    c = obtener_controlador()
    for _ in range(3):
        servicios.agregar_pagina(escaneo, c.escanear("falso", color=True, dpi=200))
    venta = servicios.cobrar(escaneo, "pdf")
    escaneo.refresh_from_db()
    assert escaneo.estado == "cobrado" and escaneo.paginas == 3 and escaneo.venta == venta
    ruta = servicios.ruta_archivo(escaneo)
    assert ruta.suffix == ".pdf" and ruta.is_relative_to(datos / "escaneos")
    assert pymupdf.open(ruta).page_count == 3
    [linea] = venta.lineas.all()
    assert (linea.nombre, linea.cantidad, linea.precio_unitario, venta.total) == ("Escaneo", 3, Decimal("25"), Decimal("75"))


def test_una_pagina_en_jpg(escaneo, datos):
    servicios.agregar_pagina(escaneo, obtener_controlador().escanear("falso", color=True, dpi=200))
    servicios.cobrar(escaneo, "jpg")
    ruta = servicios.ruta_archivo(escaneo)
    assert ruta.suffix == ".jpg" and Image.open(ruta).size[0] > 0


def test_jpg_con_varias_paginas_sale_en_pdf(escaneo, datos):
    for _ in range(2):
        servicios.agregar_pagina(escaneo, obtener_controlador().escanear("falso", color=True, dpi=200))
    servicios.cobrar(escaneo, "jpg")
    assert servicios.ruta_archivo(escaneo).suffix == ".pdf"


def test_escaneo_pasa_a_hoy_en_caja(escaneo, datos):
    from trabajos.resumen import resumen_del_dia

    servicios.agregar_pagina(escaneo, obtener_controlador().escanear("falso", color=True, dpi=200))
    servicios.cobrar(escaneo, "pdf")
    assert resumen_del_dia().papeleria == Decimal("25")


def test_sin_articulo_escaneo_no_cobra(escaneo, datos):
    Articulo.objects.filter(nombre="Escaneo").update(activo=False)
    servicios.agregar_pagina(escaneo, obtener_controlador().escanear("falso", color=True, dpi=200))
    with pytest.raises(servicios.ArticuloFaltante):
        servicios.cobrar(escaneo, "pdf")
    assert Venta.objects.count() == 0 and Escaneo.objects.get().estado == "borrador"


def test_cobrar_sin_paginas_no_hace_nada(escaneo, datos):
    with pytest.raises(ValueError):
        servicios.cobrar(escaneo, "pdf")

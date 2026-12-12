from decimal import Decimal

import pytest

from papeleria.catalogo_inicial import PRODUCTOS, cargar
from papeleria.models import Articulo

pytestmark = pytest.mark.django_db


def test_la_lista_tiene_los_productos_del_pdf_sin_controles():
    assert len(PRODUCTOS) == 55  # 57 del PDF menos los 2 controles de consola
    assert ("Case PC", "900.00") in PRODUCTOS and ("Hoja Maquinilla", "1.00") in PRODUCTOS


def test_cargar_crea_los_productos():
    Articulo.objects.all().delete()
    assert cargar(Articulo) == 55
    assert Articulo.objects.get(nombre="UHU 60Ml").precio == Decimal("140.00")


def test_cargar_no_duplica_ni_pisa_precios_editados():
    Articulo.objects.all().delete()
    Articulo.objects.create(nombre="case pc", precio=Decimal("850"))
    assert cargar(Articulo) == 54
    assert cargar(Articulo) == 0
    assert Articulo.objects.get(nombre__iexact="case pc").precio == Decimal("850")


def test_orden_alfabetico_sin_importar_mayusculas():
    nombres = list(Articulo.objects.values_list("nombre", flat=True))
    assert nombres == sorted(nombres, key=str.lower)

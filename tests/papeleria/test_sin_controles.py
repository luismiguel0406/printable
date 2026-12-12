"""Los controles de consola ya no se venden en Papelería."""
import importlib
from decimal import Decimal

import pytest
from django.apps import apps as django_apps

from papeleria.catalogo_inicial import PRODUCTOS
from papeleria.models import Articulo, LineaVenta, Venta

pytestmark = pytest.mark.django_db
migracion = importlib.import_module("papeleria.migrations.0004_quitar_controles_de_juego")


def test_el_catalogo_inicial_no_trae_controles():
    assert not [n for n, _ in PRODUCTOS if "contro" in n.lower()]


def test_se_borran_los_que_nunca_se_vendieron_y_se_ocultan_los_vendidos():
    ps5 = Articulo.objects.create(nombre="Contro ps5", precio=Decimal("25"))
    gc = Articulo.objects.create(nombre="Control gamecube", precio=Decimal("25"))
    lapiz = Articulo.objects.create(nombre="Lápiz", precio=Decimal("10"))
    v = Venta.objects.create(total=Decimal("25"))
    LineaVenta.objects.create(venta=v, articulo=gc, nombre=gc.nombre, cantidad=1, precio_unitario=Decimal("25"), subtotal=Decimal("25"))
    migracion.quitar(django_apps, None)
    assert not Articulo.objects.filter(pk=ps5.pk).exists()
    gc.refresh_from_db()
    assert not gc.activo and Articulo.objects.get(pk=lapiz.pk).activo
